FROM registry.suse.com/bci/python:3.10

LABEL maintainer="Harvester Team"
LABEL description="Harvester Robot Framework E2E Test Suite"

ARG ARCH=amd64
ENV ARCH=${ARCH}

# Set working directory
WORKDIR /harvester-robot-tests

RUN zypper rm -y container-suseconnect && \
    zypper --no-gpg-checks ref && \
    zypper in -y git curl openssh-clients iputils vim && zypper clean -a

ARG KUBECTL_VERSION=v1.35.5
ARG KUBECTL_SHA256_amd64=90f75ea6ecc9ea5633262e1c0b83a40560003b30fc94a04cb099404fcef0c224
ARG KUBECTL_SHA256_arm64=ac69e06fd6860d69786692f5af1c3a1208ed54f8366a4d97ab15c172e99765ee

RUN KUBECTL_SHA256=KUBECTL_SHA256_${ARCH} && \
    curl -sfL https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/${ARCH}/kubectl > /usr/bin/kubectl && \
    echo "${!KUBECTL_SHA256}  /usr/bin/kubectl" | sha256sum -c - && \
    chmod +x /usr/bin/kubectl

RUN --mount=from=dir_apiclient,target=/tmp/apiclient cp -r /tmp/apiclient /

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Headless Chromium for the GUI strategy (HARVESTER_OPERATION_STRATEGY=gui).
# `playwright install --with-deps` only supports Debian/Ubuntu, so the shared
# libraries come from zypper: libatomic1 for Playwright's bundled Node.js driver
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN zypper in -y --no-recommends \
        libatomic1 libX11-6 libXcomposite1 libXdamage1 libXext6 libXfixes3 libXrandr2 libxcb1 \
        libxkbcommon0 libasound2 libatk-1_0-0 libatk-bridge-2_0-0 libatspi0 \
        libdbus-1-3 libgbm1 libgio-2_0-0 libgobject-2_0-0 mozilla-nspr mozilla-nss \
        fontconfig dejavu-fonts && \
    zypper clean -a && \
    playwright install --only-shell chromium && \
    chmod -R a+rX /ms-playwright

# Copy test framework
COPY . .

# Set Python path
ENV PYTHONPATH=/harvester-robot-tests/libs

# Create output directory
RUN mkdir -p /tmp/harvester-test-report

# Set permissions
RUN chmod +x run.sh

# hack to avoid permission denied error when running pabot in container
RUN touch .pabotsuitenames && chmod 666 .pabotsuitenames

# Default command
ENTRYPOINT ["./run.sh"]
