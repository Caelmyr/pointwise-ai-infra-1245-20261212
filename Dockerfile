FROM python:3.11-slim
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 SALTWATCH_DB=/var/lib/saltwatch/station.sqlite
RUN mkdir -p /var/lib/saltwatch && chown 10001:10001 /var/lib/saltwatch
COPY src src
COPY tests tests
COPY examples examples
USER 10001:10001
EXPOSE 8080
CMD ["python3", "-m", "saltwatch", "serve", "--host", "0.0.0.0"]
