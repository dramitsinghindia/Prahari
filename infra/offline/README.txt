PRAHARI - INSTALLING WITHOUT INTERNET

You need, on this computer:
  - 64-bit Linux, or Windows 10/11 with Docker Desktop
  - Docker 24 or newer with the "docker compose" command
  - 12 GB of memory for Docker (8 GB if the kit was built with the Qwen3 model)
  - 35 GB of free disk

Linux:    sudo ./install.sh
          Installs to /opt/prahari. Another place: ./install.sh --dir /srv/prahari

Windows:  Open PowerShell in this folder and run
          powershell -ExecutionPolicy Bypass -File .\install.ps1
          Installs to C:\prahari. Another place: add  -Dir D:\prahari

The installer first checks every file and prints a fingerprint. Compare it with
the one written down when the kit was built. If they differ, stop.

At the end it prints the address of the console and the administrator's password,
once. Write the password down.

To upgrade, run the installer of the newer kit the same way. It backs up the
database first and keeps your settings and data.

Nothing here contacts a network. The guide is in the installed folder:
apps/docs/docs/operations/offline-install.md
