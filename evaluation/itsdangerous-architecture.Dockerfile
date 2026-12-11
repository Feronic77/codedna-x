FROM codedna-itsdangerous-pytest:local
RUN python -m pip install --no-cache-dir --only-binary=:all: simplejson==3.19.3
