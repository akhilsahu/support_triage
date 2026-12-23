# Shared Chroma search

Every API process and ingestion worker serving the same knowledge collection must use the same Chroma server, collection name, embedding configuration and writer-lock directory. The browser talks only to the application API. The Compose service has no published port.

For the development Compose stack, apply both files to the same project: `docker compose -f docker-compose.yml -f docker-compose.chroma.yml up -d`. The overlay supplies the server endpoint and shared lock volume. A fresh volume starts empty. For an installation with existing knowledge, restore its index before enabling the overlay.

For the production Compose stack:

1. Record the deployed Chroma version, index location and a known published source revision. Use a staging copy to check compatibility with the server image (1.5.9). Account for sources written by each worker if they previously used separate directories. Separate Chroma stores cannot be merged by overlaying their SQLite files.
2. Quiesce all writers and take a consistent backup of the complete existing index directory. Restore a **separate** copy at `/var/lib/support247/chroma-server` with permissions appropriate for the server container. The original directory remains available to other existing consumers, including separately configured memory storage. Keep a recoverable copy before opening a store with a different version.
3. Set `COMPOSE_PROFILES=shared-search` and `CHROMA_SERVER_HOST=chroma` in the deployment environment. The private Compose endpoint uses port 8000. Start the Chroma service, then roll all API processes and workers to the new endpoint. External workers need private connectivity to the same service. Writers on separate hosts also need a shared filesystem that supports POSIX advisory locks for the existing embedding compatibility check.
4. Check an existing published source through the visitor path. Add a staging source while that reader is still running. Wait for Ready and ask about a fact unique to the new revision. Confirm the citation and repeat from another reader before admitting traffic.
5. If verification fails before accepting writes, stop the new consumers and revert the endpoint and profile together. After new writes, reconcile or reindex those revisions before switching back.

Without a server endpoint the app retains its embedded store for single-process use. Embedded clients in separate processes do not provide the verified visibility guarantee. Readiness checks validate scoped vector search; external model availability is separate.
