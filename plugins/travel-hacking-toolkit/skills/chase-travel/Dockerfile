# To pin the base image, replace :latest with @sha256:<digest>
# (README "Pinning Docker images"). This image receives login credentials.
FROM ghcr.io/borski/patchright-docker:latest

COPY scripts/ /scripts/

CMD ["script", "/scripts/search_flights.py", "--help"]
