FROM python:3.12-slim
WORKDIR /opt/relay
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY router.py .
USER 65534:65534
ENTRYPOINT ["python", "router.py"]
