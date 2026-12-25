FROM restic/restic:0.20.0 AS restic
FROM postgres:18-alpine
COPY --from=restic /usr/bin/restic /usr/local/bin/restic
COPY infra/backup.sh /backup.sh
ENTRYPOINT ["sh", "/backup.sh"]
CMD ["nightly"]
