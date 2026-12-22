FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY puente.py .
USER 65534:65534
ENV OWEN_BIND=0.0.0.0
EXPOSE 8080
CMD ["python", "-B", "puente.py"]
