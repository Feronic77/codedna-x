# Security

Run on loopback for a single trusted operator. Local import grants the application read access to the path the operator selects. Run under a dedicated account before expanding access. A reverse proxy or public deployment requires authentication, authorization, request limits and isolation per user.

Import only credential-free GitHub HTTPS URLs or an operator-selected local working tree with its own .git directory. Disable Git hooks, global/system configuration, credential helpers and nonapproved clone protocols. Avoid checking out imported trees during analysis. Do not import highly sensitive repositories. Pattern-based masking is best effort. Do not send evidence to remote language models.

Never run tests on the host. The optional runner requires explicit opt-in, a known local Python image and a Linux Docker daemon. Stage tracked regular files only. Use inert arguments and a fixed unittest command against the same baseline test suite. Use a non-root user, a read-only root filesystem, limited writable temporary storage, no host mounts, dropped capabilities, network disabled, CPU/RAM/PID limits and wall-clock timeout. Omitting stdout from reports reduces disclosure and resource risks. Test exit statuses come from untrusted processes and should be interpreted only alongside suite provenance. Docker shares the guest kernel. A dedicated disposable VM is appropriate for stronger isolation.

Send vulnerability reports privately to the repository owner after publication.
