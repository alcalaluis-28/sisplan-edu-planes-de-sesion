FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends libreoffice-writer fonts-crosextra-carlito fonts-dejavu-core && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /usr/local/share/fonts/sisplan && cp app/static/fonts/*.ttf /usr/local/share/fonts/sisplan/ && fc-cache -f

EXPOSE 5000

CMD ["python", "run.py"]
