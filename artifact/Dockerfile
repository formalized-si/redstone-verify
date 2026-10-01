FROM ubuntu:22.04

# Source revisions match the toolchain used for the Linux measurements.
ARG BUILD_JOBS=4
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential ca-certificates curl git clang bison flex libfl-dev gawk gperf \
    autoconf automake libreadline-dev tcl-dev libffi-dev pkg-config zlib1g-dev \
    libgmp-dev libboost-system-dev libboost-python-dev libboost-filesystem-dev \
    python3 python3-pip python3-venv unzip xz-utils \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m pip install --no-cache-dir numpy==2.2.6 scipy==1.15.3 matplotlib==3.10.0

WORKDIR /opt/tool-sources
RUN git clone https://github.com/YosysHQ/yosys.git && cd yosys \
    && git checkout 6d2c445aebd37261d0e33ed4d90d09fd1a7bf618 \
    && git submodule update --init --recursive \
    && make -j${BUILD_JOBS} CONFIG=gcc && make install
RUN git clone https://github.com/steveicarus/iverilog.git && cd iverilog \
    && git checkout dfeee909ed9f20b4870dd93423156c0170c0e1ff \
    && sh autoconf.sh && ./configure && make -j${BUILD_JOBS} && make install
RUN git clone https://github.com/arminbiere/cadical.git && cd cadical \
    && git checkout c60730422e758ef1cebe7aeddf2dda31c996bf04 \
    && ./configure && make -j${BUILD_JOBS} && install -m755 build/cadical /usr/local/bin/cadical

RUN curl -fsSL https://sh.rustup.rs -o /tmp/rustup.sh \
    && sh /tmp/rustup.sh -y --profile minimal --default-toolchain 1.95.0
RUN curl -fsSL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh -o /tmp/elan.sh \
    && sh /tmp/elan.sh -y --default-toolchain leanprover/lean4:v4.33.1
ENV PATH=/root/.cargo/bin:/root/.elan/bin:/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin

WORKDIR /artifact
COPY . .
RUN make setup && cd lean && lake build
RUN dpkg-query -W > /opt/tool-sources/debian-packages.txt \
    && python3 -m pip freeze > /opt/tool-sources/python-packages.txt
CMD ["sh", "artifact/smoke.sh"]
