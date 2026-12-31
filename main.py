"""ALIBI backend Phase A: secure catalog foundation.
Neon = system of record. Catalog independent of Printful; variant-level
fulfillment mapping. Images: object storage (R2/S3) if configured, else
local uploads dir (dev only)."""
import os, hashlib, hmac, time, secrets, re
from fastapi import FastAPI, Request, HTTPException, UploadFile, File
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="ALIBI")
DB = os.environ.get("DATABASE_URL")
ADMIN_PASSWORD = os.environ.get("ALIBI_ADMIN_PASSWORD", "")
SECRET = os.environ.get("ALIBI_SECRET", "")
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

def conn():
    import psycopg
    from psycopg.rows import dict_row
    return psycopg.connect(DB, row_factory=dict_row)

MIGRATIONS = [
 ("001_products", """CREATE TABLE IF NOT EXISTS products(
   id serial PRIMARY KEY, name text NOT NULL, slug text UNIQUE NOT NULL,
   description text DEFAULT '', price_cents int NOT NULL DEFAULT 0,
   product_type text DEFAULT '', categories text[] DEFAULT '{}',
   sizes text[] DEFAULT '{}', colors text[] DEFAULT '{}',
   images text[] DEFAULT '{}', published boolean DEFAULT false,
   printful_product_id text, created_at timestamptz DEFAULT now(),
   updated_at timestamptz DEFAULT now())"""),
 ("002_orders", """CREATE TABLE IF NOT EXISTS orders(
   id serial PRIMARY KEY, stripe_session_id text UNIQUE, status text DEFAULT 'pending',
   total_cents int, items jsonb, customer jsonb, printful_order_id text,
   created_at timestamptz DEFAULT now())"""),
 ("003_variants", """CREATE TABLE IF NOT EXISTS product_variants(
   id serial PRIMARY KEY, product_id int REFERENCES products(id) ON DELETE CASCADE,
   size text DEFAULT '', color text DEFAULT '', price_cents int,
   available boolean DEFAULT true, printful_variant_id text,
   printful_sync_variant_id text, print_file_ref text, placement jsonb,
   fulfillment_status text DEFAULT 'unmapped',
   UNIQUE(product_id,size,color))"""),
 ("004_categories", """CREATE TABLE IF NOT EXISTS categories(
   id serial PRIMARY KEY, name text UNIQUE NOT NULL, kind text DEFAULT 'category')"""),
 ("005_product_state", """ALTER TABLE products ADD COLUMN IF NOT EXISTS
   status text DEFAULT 'draft', ADD COLUMN IF NOT EXISTS featured boolean DEFAULT false,
   ADD COLUMN IF NOT EXISTS seo_title text DEFAULT '', ADD COLUMN IF NOT EXISTS seo_description text DEFAULT ''"""),
 ("007_media", """CREATE TABLE IF NOT EXISTS media(
   id serial PRIMARY KEY, album text NOT NULL, url text NOT NULL,
   caption text DEFAULT '', sort int DEFAULT 0, active boolean DEFAULT true,
   created_at timestamptz DEFAULT now())"""),
 ("006_webhook_events", """CREATE TABLE IF NOT EXISTS webhook_events(
   id serial PRIMARY KEY, provider text, event_id text, payload jsonb,
   processed_at timestamptz DEFAULT now(), UNIQUE(provider,event_id))"""),
]

def migrate():
    if not DB:
        print("WARNING: DATABASE_URL not set; catalog API disabled"); return
    with conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS schema_migrations(name text PRIMARY KEY, applied_at timestamptz DEFAULT now())")
        done = {r["name"] for r in c.execute("SELECT name FROM schema_migrations").fetchall()}
        for name, sql in MIGRATIONS:
            if name not in done:
                c.execute(sql); c.execute("INSERT INTO schema_migrations(name) VALUES(%s)", (name,))
                print("migration", name)
        for cat in ["Hats","T-Shirts","Socks","Hoodies","Art","Accessories"]:
            c.execute("INSERT INTO categories(name,kind) VALUES(%s,'category') ON CONFLICT DO NOTHING", (cat,))
        for col in ["New arrivals","Best sellers","Collection 001"]:
            c.execute("INSERT INTO categories(name,kind) VALUES(%s,'collection') ON CONFLICT DO NOTHING", (col,))

@app.on_event("startup")
def startup():
    migrate()  # fail loudly: bad DB config = failed deploy, not silent

# --- auth: expiring signed session, rate-limited login, logout ---
_sessions = {}   # token -> expiry (single-instance; move to DB if scaled)
_attempts = {}   # ip -> [timestamps]

def require_admin(req: Request):
    tok = req.cookies.get("alibi_admin", "")
    if not tok or _sessions.get(tok, 0) < time.time():
        raise HTTPException(401, "Login required")

@app.post("/api/admin/login")
async def login(req: Request):
    ip = req.client.host if req.client else "?"
    now = time.time()
    _attempts[ip] = [t for t in _attempts.get(ip, []) if now - t < 300]
    if len(_attempts[ip]) >= 5: raise HTTPException(429, "Too many attempts")
    body = await req.json()
    if not ADMIN_PASSWORD or not hmac.compare_digest(body.get("password", ""), ADMIN_PASSWORD):
        _attempts[ip].append(now); raise HTTPException(401, "Wrong password")
    tok = secrets.token_urlsafe(32)
    _sessions[tok] = now + 7 * 86400
    r = JSONResponse({"ok": True})
    r.set_cookie("alibi_admin", tok, httponly=True, secure=True, samesite="lax", max_age=7*86400)
    return r

@app.post("/api/admin/logout")
def logout(req: Request):
    _sessions.pop(req.cookies.get("alibi_admin", ""), None)
    r = JSONResponse({"ok": True}); r.delete_cookie("alibi_admin"); return r

@app.get("/healthz")
def healthz():
    return {"ok": True, "db": bool(DB), "admin_configured": bool(ADMIN_PASSWORD)}

# --- public catalog ---
@app.get("/api/products")
def products(category: str = ""):
    if not DB: return {"products": [], "note": "DATABASE_URL not set"}
    with conn() as c:
        q = """SELECT id,name,slug,description,price_cents,product_type,categories,
               sizes,colors,images,featured FROM products
               WHERE published AND status='published'"""
        rows = c.execute(q + (" AND %s = ANY(categories)" if category else "") +
                     " ORDER BY created_at DESC", (category,) if category else ()).fetchall()
        for p in rows:
            p["variants"] = c.execute(
            "SELECT id,size,color,price_cents,available FROM product_variants WHERE product_id=%s",
                (p["id"],)).fetchall()
    return {"products": rows}

@app.get("/api/categories")
def categories():
    if not DB: return {"categories": []}
    with conn() as c:
        return {"categories": c.execute("SELECT * FROM categories ORDER BY kind,name").fetchall()}

# --- admin catalog ---
@app.get("/api/admin/products")
def admin_products(req: Request):
    require_admin(req)
    with conn() as c:
        rows = c.execute("SELECT * FROM products ORDER BY created_at DESC").fetchall()
        for p in rows:
            p["variants"] = c.execute("SELECT * FROM product_variants WHERE product_id=%s", (p["id"],)).fetchall()
    return {"products": rows}

@app.post("/api/admin/products")
async def save_product(req: Request):
    require_admin(req); b = await req.json()
    slug = b.get("slug") or re.sub(r"[^a-z0-9]+", "-", b["name"].lower()).strip("-")
    status = b.get("status", "published" if b.get("published") else "draft")
    with conn() as c:
        if b.get("id"):
            row = c.execute("""UPDATE products SET name=%s,description=%s,price_cents=%s,product_type=%s,
              categories=%s,sizes=%s,colors=%s,images=%s,published=%s,status=%s,featured=%s,
              seo_title=%s,seo_description=%s,printful_product_id=%s,updated_at=now()
              WHERE id=%s RETURNING *""",
              (b["name"], b.get("description",""), int(b.get("price_cents",0)),
               b.get("product_type",""), b.get("categories",[]), b.get("sizes",[]),
               b.get("colors",[]), b.get("images",[]), status == "published", status,
               bool(b.get("featured")), b.get("seo_title",""), b.get("seo_description",""),
               b.get("printful_product_id"), b["id"])).fetchone()
            if not row:
                raise HTTPException(404, "product not found")
        else:
            row = c.execute("""INSERT INTO products(name,slug,description,price_cents,product_type,
              categories,sizes,colors,images,published,status,featured,seo_title,seo_description,printful_product_id)
              VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
              ON CONFLICT(slug) DO UPDATE SET name=EXCLUDED.name,description=EXCLUDED.description,
              price_cents=EXCLUDED.price_cents,product_type=EXCLUDED.product_type,
              categories=EXCLUDED.categories,sizes=EXCLUDED.sizes,colors=EXCLUDED.colors,
              images=EXCLUDED.images,published=EXCLUDED.published,status=EXCLUDED.status,
              featured=EXCLUDED.featured,seo_title=EXCLUDED.seo_title,
              seo_description=EXCLUDED.seo_description,printful_product_id=EXCLUDED.printful_product_id,
              updated_at=now() RETURNING *""",
              (b["name"], slug, b.get("description",""), int(b.get("price_cents",0)),
               b.get("product_type",""), b.get("categories",[]), b.get("sizes",[]),
               b.get("colors",[]), b.get("images",[]), status == "published", status,
               bool(b.get("featured")), b.get("seo_title",""), b.get("seo_description",""),
               b.get("printful_product_id"))).fetchone()
        keep = [(v.get("size",""), v.get("color","")) for v in b.get("variants", [])]
        existing = c.execute("SELECT size,color FROM product_variants WHERE product_id=%s", (row["id"],)).fetchall()
        for e in existing:
            if (e["size"], e["color"]) not in keep:
                c.execute("DELETE FROM product_variants WHERE product_id=%s AND size=%s AND color=%s",
                          (row["id"], e["size"], e["color"]))
        for v in b.get("variants", []):
            mapped = bool(v.get("printful_variant_id"))
            c.execute("""INSERT INTO product_variants(product_id,size,color,price_cents,available,
              printful_variant_id,printful_sync_variant_id,print_file_ref,fulfillment_status)
              VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)
              ON CONFLICT(product_id,size,color) DO UPDATE SET
              price_cents=EXCLUDED.price_cents,available=EXCLUDED.available,
              printful_variant_id=EXCLUDED.printful_variant_id,
              printful_sync_variant_id=EXCLUDED.printful_sync_variant_id,
              print_file_ref=EXCLUDED.print_file_ref,
              fulfillment_status=EXCLUDED.fulfillment_status""",
              (row["id"], v.get("size",""), v.get("color",""), v.get("price_cents"),
               v.get("available", True), v.get("printful_variant_id"),
               v.get("printful_sync_variant_id"), v.get("print_file_ref"),
               "connected" if mapped else "unmapped"))
    return {"product": row}

@app.post("/api/admin/products/{pid}/duplicate")
def duplicate(pid: int, req: Request):
    require_admin(req)
    with conn() as c:
        p = c.execute("SELECT * FROM products WHERE id=%s", (pid,)).fetchone()
        if not p: raise HTTPException(404)
        row = c.execute("""INSERT INTO products(name,slug,description,price_cents,product_type,
              categories,sizes,colors,images,published,status,featured)
              VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,false,'draft',false) RETURNING *""",
              (p["name"]+" copy", p["slug"]+"-copy-"+secrets.token_hex(3), p["description"],
               p["price_cents"], p["product_type"], p["categories"], p["sizes"], p["colors"], p["images"])).fetchone()
        c.execute("""INSERT INTO product_variants(product_id,size,color,price_cents,available,
              printful_variant_id,printful_sync_variant_id,print_file_ref,fulfillment_status)
              SELECT %s,size,color,price_cents,available,printful_variant_id,
              printful_sync_variant_id,print_file_ref,fulfillment_status
              FROM product_variants WHERE product_id=%s""", (row["id"], pid))
        return {"product": row}

@app.delete("/api/admin/products/{pid}")
def delete_product(pid: int, req: Request):
    require_admin(req)
    with conn() as c: c.execute("DELETE FROM products WHERE id=%s", (pid,))
    return {"ok": True}

@app.delete("/api/admin/categories/{name}")
def delete_category(name: str, req: Request):
    require_admin(req)
    with conn() as c:
        c.execute("DELETE FROM categories WHERE name=%s", (name,))
        c.execute("UPDATE products SET categories=array_remove(categories,%s)", (name,))
    return {"ok": True}

@app.post("/api/admin/categories")
async def add_category(req: Request):
    require_admin(req); b = await req.json()
    with conn() as c:
        c.execute("INSERT INTO categories(name,kind) VALUES(%s,%s) ON CONFLICT DO NOTHING",
                  (b["name"], b.get("kind","category")))
    return {"ok": True}

# --- image upload: R2/S3 if configured, else local (dev) ---
@app.post("/api/admin/upload")
async def upload(req: Request, file: UploadFile = File(...)):
    require_admin(req)
    if file.content_type not in ("image/jpeg","image/png","image/webp"):
        raise HTTPException(400, "JPEG/PNG/WebP only")
    data = await file.read()
    if len(data) > 8 * 1024 * 1024: raise HTTPException(400, "Max 8MB")
    name = secrets.token_hex(8) + os.path.splitext(file.filename or "img.jpg")[1].lower()
    if os.environ.get("R2_BUCKET"):
        import boto3
        s3 = boto3.client("s3", endpoint_url=os.environ["R2_ENDPOINT"],
            aws_access_key_id=os.environ["R2_ACCESS_KEY"],
            aws_secret_access_key=os.environ["R2_SECRET_KEY"])
        s3.put_object(Bucket=os.environ["R2_BUCKET"], Key=name, Body=data, ContentType=file.content_type)
        return {"url": os.environ["R2_PUBLIC_URL"].rstrip("/") + "/" + name}
    with open(os.path.join(UPLOAD_DIR, name), "wb") as f: f.write(data)
    return {"url": "/uploads/" + name, "note": "local storage; configure R2 for production"}

@app.get("/api/media")
def media(album: str = ""):
    if not DB: return {"media": []}
    with conn() as c:
        q = "SELECT * FROM media WHERE active"
        rows = c.execute(q + (" AND album=%s" if album else "") + " ORDER BY sort,created_at",
                         (album,) if album else ()).fetchall()
    return {"media": rows}

@app.get("/api/admin/media")
def admin_media(req: Request):
    require_admin(req)
    with conn() as c:
        return {"media": c.execute("SELECT * FROM media ORDER BY album,sort,created_at").fetchall()}

@app.post("/api/admin/media")
async def add_media(req: Request):
    require_admin(req); b = await req.json()
    with conn() as c:
        row = c.execute("INSERT INTO media(album,url,caption,sort) VALUES(%s,%s,%s,%s) RETURNING *",
                        (b["album"], b["url"], b.get("caption",""), int(b.get("sort",0)))).fetchone()
    return {"media": row}

@app.delete("/api/admin/media/{mid}")
def delete_media(mid: int, req: Request):
    require_admin(req)
    with conn() as c: c.execute("DELETE FROM media WHERE id=%s", (mid,))
    return {"ok": True}

app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

@app.get("/admin")
def admin_page(): return FileResponse("static/admin.html")

@app.get("/shop")
def shop_page(): return FileResponse("static/shop.html")

@app.get("/product/{slug}")
def product_page(slug: str): return FileResponse("static/product.html")

@app.get("/shop/{category}")
def category_page(category: str):
    if category not in {"hats","tshirts","socks","hoodies","art","accessories"}:
        raise HTTPException(404)
    return FileResponse("static/category.html")

@app.get("/bag")
def bag_page(): return FileResponse("static/bag.html")

@app.get("/search")
def search_page(): return FileResponse("static/search.html")

app.mount("/", StaticFiles(directory="static", html=True), name="static")
