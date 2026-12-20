FROM nginx:alpine
COPY index.html /usr/share/nginx/html/
COPY css /usr/share/nginx/html/css
COPY js /usr/share/nginx/html/js
RUN mkdir -p /etc/nginx/templates && printf 'server { listen 10000; root /usr/share/nginx/html; location / { try_files $uri /index.html; } }\n' > /etc/nginx/templates/default.conf.template
