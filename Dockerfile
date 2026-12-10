FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home appuser
COPY app.py converter.py serve.py index.html template.csv example.txt ./
USER appuser
EXPOSE 8080
CMD ["python", "serve.py"]
