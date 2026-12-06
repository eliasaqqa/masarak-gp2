FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn==23.0.0
COPY . .
EXPOSE 5000
# create tables + demo data on first start, then serve
CMD ["sh", "-c", "flask --app run init-db && (flask --app run seed || true) && gunicorn -w 2 --threads 4 -b 0.0.0.0:5000 run:app"]
