FROM python:3.11-slim

RUN sed -i 's|http://deb.debian.org/|https://deb.debian.org/|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update && apt-get install -y --no-install-recommends libreoffice-writer fonts-crosextra-carlito fonts-dejavu-core && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /usr/local/share/fonts/sisplan && cp app/static/fonts/*.ttf /usr/local/share/fonts/sisplan/ && fc-cache -f

EXPOSE 5000

CMD ["sh", "-c", "if [ -n \"$RAILWAY_ENVIRONMENT_ID\" ]; then exec python scripts/iniciar_railway.py; fi; exec python run.py"]
