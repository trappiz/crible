[Docs home](../README.md) › Running crible

# Run on a NAS

crible on a Synology, on Unraid, or on any small server that runs Docker.

It is the same as [Run with Docker](docker.md): two containers and one volume. Images exist for amd64 and
arm64.

## Install

1. Copy the repository to the NAS. `docker-compose.yml` alone is enough when you use the ready-made image.
2. Get the image, then start:

   ```bash
   docker compose pull
   docker compose up -d
   ```

3. Open `http://<address of the NAS>:8000`. To use another port, set `CRIBLE_PORT` in a `.env` file beside
   `docker-compose.yml`.
4. If you have a reverse proxy, that of the NAS for example, point it at the `api` container, port 8000.

The data is in the volume `crible-data` and survives restarts and upgrades.

> **Deploy it on a private network.** There is no sign-in unless you turn on [single sign-on](../SSO.md). Never
> forward port 8000 from your router. From outside, go through a VPN, or a reverse proxy with https and a sign-in. (An open door is [OWASP
> A05](https://owasp.org/Top10/A05_2021-Security_Misconfiguration/), security misconfiguration.)

## On a small machine

- **Memory**: a full rebuild of the snapshot is the heavy moment, about 1 GB for each process. There is one
  unless you set `CRIBLE_COMPUTE_WORKERS`. Leave it at one.
- **Disk**: the complete published dataset takes 4.5 GB, and needs 7 GB free while it unpacks.
- **Network**: the crawl is slow on purpose. Leave `CRIBLE_EDGAR_BULK` off unless 1.4 GB a week is nothing to
  you.

Too heavy still? Use [the command line with the light dataset](cli.md): 170 MB, no crawler.

## Next

- [Settings](configuration.md) — port, contact address, request budget
- [Keep the data fresh](keeping-data-fresh.md)
- [Troubleshooting](troubleshooting.md)
