FROM python:3.12-slim-bookworm
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY app.py .
COPY templates/ templates/
COPY static/ static/
ENV PYTHONUNBUFFERED=1
CMD ["python", "app.py"]
