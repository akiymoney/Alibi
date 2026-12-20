"""ALIBI backend: product catalog in Neon, private admin, public storefront API.
Catalog independent of Printful; fulfillment mapping separate (Phase 4)."""
import os, hashlib, hmac, time, json
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="ALIBI")
DB = os.environ.get("DATABASE_URL")
ADMIN_PASSWORD = os.environ.get("ALIBI_ADMIN_PASSWORD", "")
SECRET = os.environ.get("ALIBI_SECRET", ADMIN_PASSWORD)

def conn():
    import psycopg
    from psycopg.rows import dict_row
    return psycopg.connect(DB, row_factory=dict_row)

def init_db():
    if not DB: return
    with conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS products(
          id serial PRIMARY KEY, name text NOT NULL, slug text UNIQUE NOT NULL,
          description text DEFAULT '', price_cents int NOT NULL DEFAULT 0,
          product_type text DEFAULT '', categories text[] DEFAULT '{}',
          sizes text[] DEFAULT '{}', colors text[] DEFAULT '{}',
          images text[] DEFAULT '{}', published boolean DEFAULT false,
          printful_product_id text, created_at timestamptz DEFAULT now(),
          updated_at timestamptz DEFAULT now())""")
        c.execute("""CREATE TABLE IF NOT EXISTS orders(
          id serial PRIMARY KEY, stripe_session_id text UNIQUE, status text DEFAULT 'pending',
          total_cents int, items jsonb, customer jsonb, printful_order_id text,
          created_at timestamptz DEFAULT now())""")

@app.on_event("startup")
def startup():
    try: init_db()
    except Exception as e: print("db init:", e)

def token():
    return hmac.new(SECRET.encode(), b"alibi-admin", hashlib.sha256).hexdigest()

def require_admin(req: Request):
    if not ADMIN_PASSWORD: raise HTTPException(503, "Admin not configured")
    if not hmac.compare_digest(req.cookies.get("alibi_admin", ""), token()):
        raise HTTPException(401, "Login required")

@app.post("/api/admin/login")
async def login(req: Request):
    body = await req.json()
    if not ADMIN_PASSWORD or not hmac.compare_digest(body.get("password", ""), ADMIN_PASSWORD):
        raise HTTPException(401, "Wrong password")
    r = JSONResponse({"ok": True})
    r.set_cookie("alibi_admin", token(), httponly=True, secure=True, samesite="lax", max_age=30*86400)
    return r

@app.get("/api/products")
def products(category: str = ""):
    if not DB: return {"products": [], "note": "DATABASE_URL not set"}
    with conn() as c:
        if category:
            rows = c.execute("SELECT * FROM products WHERE published AND %s = ANY(categories) ORDER BY created_at DESC", (category,)).fetchall()
        else:
            rows = c.execute("SELECT * FROM products WHERE published ORDER BY created_at DESC").fetchall()
    return {"products": rows}

@app.get("/api/admin/products")
def admin_products(req: Request):
    require_admin(req)
    with conn() as c:
        return {"products": c.execute("SELECT * FROM products ORDER BY created_at DESC").fetchall()}

@app.post("/api/admin/products")
async def save_product(req: Request):
    require_admin(req)
    b = await req.json()
    slug = b.get("slug") or "-".join(b["name"].lower().split())
    with conn() as c:
        row = c.execute("""INSERT INTO products(name,slug,description,price_cents,product_type,
          categories,sizes,colors,images,published,printful_product_id)
          VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
          ON CONFLICT(slug) DO UPDATE SET name=EXCLUDED.name,description=EXCLUDED.description,
          price_cents=EXCLUDED.price_cents,product_type=EXCLUDED.product_type,
          categories=EXCLUDED.categories,sizes=EXCLUDED.sizes,colors=EXCLUDED.colors,
          images=EXCLUDED.images,published=EXCLUDED.published,
          printful_product_id=EXCLUDED.printful_product_id,updated_at=now()
          RETURNING *""",
          (b["name"], slug, b.get("description",""), int(b.get("price_cents",0)),
           b.get("product_type",""), b.get("categories",[]), b.get("sizes",[]),
           b.get("colors",[]), b.get("images",[]), bool(b.get("published")),
           b.get("printful_product_id"))).fetchone()
    return {"product": row}

@app.delete("/api/admin/products/{pid}")
def delete_product(pid: int, req: Request):
    require_admin(req)
    with conn() as c:
        c.execute("DELETE FROM products WHERE id=%s", (pid,))
    return {"ok": True}

@app.get("/admin")
def admin_page():
    return FileResponse("static/admin.html")

app.mount("/", StaticFiles(directory="static", html=True), name="static")
