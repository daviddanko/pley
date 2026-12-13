FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CONFIG_DIR=/config
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY pley/ ./pley/
VOLUME /config
EXPOSE 4010
ENTRYPOINT ["python", "-m", "pley"]
CMD ["serve"]
