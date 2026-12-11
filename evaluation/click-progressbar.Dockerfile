FROM codedna-itsdangerous-pytest:local

RUN apt-get update && apt-get install -y --no-install-recommends less && rm -rf /var/lib/apt/lists/*

# Let subprocesses use the extracted snapshot and give version tests package metadata.
RUN python -c "import pathlib, sysconfig; site = pathlib.Path(sysconfig.get_path('purelib')); (site / 'codedna_snapshot.pth').write_text('/tmp/src\n', encoding='utf-8'); metadata = site / 'click-8.5.0.dev0.dist-info'; metadata.mkdir(); (metadata / 'METADATA').write_text('Metadata-Version: 2.1\nName: click\nVersion: 8.5.0.dev0\n', encoding='utf-8')"
