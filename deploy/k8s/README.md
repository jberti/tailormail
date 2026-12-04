# Example Kubernetes manifests

Examples for k3s or any cluster. The supported and tested way to run TailorMail is Docker Compose (see `docs/operations.md`);
these files are validated in CI with `kubectl apply --dry-run=client` and are not covered by integration tests.

1. Build and push the two images, then replace `ghcr.io/example/...` in the manifests:
   `docker build -t <registry>/tailormail-backend:<tag> backend` and
   `docker build -f web/Dockerfile -t <registry>/tailormail-web:<tag> .`
2. Edit the domain in `01-config.yaml` and `50-ingress.yaml`.
3. Create the secret (see `02-secret.example.yaml`; do not commit real values).
4. `kubectl apply -f 00-namespace.yaml -f 01-config.yaml -f 10-postgres.yaml` and wait for Postgres.
5. `kubectl apply -f 20-migrate-job.yaml` and wait for it to complete.
6. `kubectl apply -f 30-api.yaml -f 31-worker.yaml -f 40-web.yaml -f 50-ingress.yaml`.

Run exactly one worker replica. Back up Postgres with `pg_dump` (a CronJob or your cloud's snapshots).
