FROM python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN python -m pip install --no-cache-dir --only-binary=:all: pytest==8.3.5 freezegun==1.5.1 iniconfig==2.0.0 packaging==24.2 pluggy==1.5.0 python-dateutil==2.9.0.post0 six==1.17.0 coverage==7.10.7
