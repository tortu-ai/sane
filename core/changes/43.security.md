**Docker images pass the release scan again.** Both runtime images now pull
their base OS's security fixes at build time, the backend image drops the
base image's unused pip, setuptools and wheel, and the frontend image drops
npm, which the runtime never runs.
