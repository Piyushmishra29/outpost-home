FROM python:3.13-alpine
RUN adduser -D -u 1000 outpost && mkdir /data && chown outpost /data
WORKDIR /app
COPY outpost ./outpost
USER outpost
ENV OUTPOST_DATA=/data PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8686
CMD ["python", "-m", "outpost"]
