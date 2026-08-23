FROM python:3.13.2-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Konkret əmr (hansı xidmət) docker-compose.yml-də hər servis üçün ayrıca təyin olunur
CMD ["python", "-m", "telegram.bot"]
