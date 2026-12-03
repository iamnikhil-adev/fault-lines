# 0003. WSL2 as the VM, not VirtualBox

Status: accepted (G9 skipped: VirtualBox is not installed).

Context: the analysis host needs Postgres 16 with pgvector, Redis and the GPU.

Decision: an idempotent provisioning script builds a WSL2 Ubuntu VM. VirtualBox adds no GPU passthrough on this laptop and was not tested.

Consequences: the classic VM demonstration is not shown; the provisioning script is still the reproducible record.
