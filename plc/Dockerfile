# OpenPLC Runtime v3 (soft PLC) with the sort-cell program compiled in:
# PRG_SortCell in Structured Text and PRG_Takeaway in Ladder Diagram.
#
# Stage 1 builds OpenPLC v3 from its GitHub repo with the project's own
#         installer (matiec IEC 61131-3 compiler, glue generator, libmodbus, ...).
# Stage L converts the ladder program (PLCopen XML, plc/ld/plc.xml) to ST with
#         xml2st, the PLCopen XML -> ST generator of the OpenPLC Editor.
# Stage 2 concatenates the ST sources and the converted ladder program and
#         compiles them exactly like the OpenPLC web UI does
#         (scripts/compile_program.sh -> iec2c -> g++).
# Stage 3 is a slim runtime image that only carries the PLC binary and the
#         six shared libraries it links against (libmodbus, snap7, OpenDNP3).
#
# Build context: the repository root (see docker-compose.yml).

ARG DEBIAN_TAG=trixie-slim

# ---------------------------------------------------------------- stage 1
FROM debian:${DEBIAN_TAG} AS openplc-base
ARG OPENPLC_REPO=https://github.com/thiagoralves/OpenPLC_v3.git
# Pinned so the build is reproducible (master as of 2026-04-04).
ARG OPENPLC_COMMIT=b5d41356dab4aeadca0dd7ca64ba542f870b595d

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN git init -q /openplc \
 && cd /openplc \
 && git remote add origin "${OPENPLC_REPO}" \
 && git fetch -q --depth 1 origin "${OPENPLC_COMMIT}" \
 && git checkout -q FETCH_HEAD

WORKDIR /openplc
# The upstream installer: apt deps, matiec, st_optimizer, glue_generator,
# OpenDNP3, libmodbus, snap7, then compiles the blank program once.
RUN MAKEFLAGS="-j$(nproc)" ./install.sh docker > /tmp/openplc_install.log 2>&1 \
 || (tail -n 80 /tmp/openplc_install.log; exit 1) \
 && rm -rf /var/lib/apt/lists/* \
 && test -x /openplc/webserver/iec2c

# ---------------------------------------------------------------- stage L
FROM python:3.12-slim AS ladder
ARG XML2ST_REPO=https://github.com/Autonomy-Logic/xml2st.git
# Pinned so the build is reproducible (main as of 2026-06-15).
ARG XML2ST_COMMIT=a880b86ed3ee0324fd8ed68b55bf8b63bc5fa95c

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*
RUN git init -q /xml2st \
 && cd /xml2st \
 && git remote add origin "${XML2ST_REPO}" \
 && git fetch -q --depth 1 origin "${XML2ST_COMMIT}" \
 && git checkout -q FETCH_HEAD \
 && pip install --no-cache-dir lxml==6.2.1 jinja2==3.1.6 pyserial==3.5

# xml2st writes program.st next to plc.xml: the POU first, then a
# CONFIGURATION, which is dropped here (99_config.st is the configuration).
COPY plc/ld/plc.xml /ld/plc.xml
RUN cd /xml2st \
 && python xml2st.py --generate-st /ld/plc.xml \
 && { echo "(* generated from plc/ld/plc.xml (Ladder Diagram) by xml2st - do not edit *)"; \
      awk '/^CONFIGURATION/ {exit} {print}' /ld/program.st; } > /ld/20_prg_takeaway_ld.st \
 && grep -q '^PROGRAM PRG_Takeaway' /ld/20_prg_takeaway_ld.st \
 && grep -q '^END_PROGRAM' /ld/20_prg_takeaway_ld.st

# ---------------------------------------------------------------- stage 2
FROM openplc-base AS program
# ST sources are concatenated in file-name order: function blocks first,
# then the main program, then the ladder program, then the
# CONFIGURATION/RESOURCE/TASK.
COPY plc/st/ /tmp/st/
COPY --from=ladder /ld/20_prg_takeaway_ld.st /tmp/st/
RUN cat /tmp/st/*.st > /openplc/webserver/st_files/sort_cell.st \
 && cd /openplc/webserver \
 && ./scripts/compile_program.sh sort_cell.st \
 && test -x core/openplc \
 && mkdir -p /out/lib \
 && cp core/openplc /out/openplc \
 && ldd core/openplc | awk '/=> \/(usr\/local\/lib|lib)\/lib(modbus|snap7|asiodnp3|asiopal|opendnp3|openpal)/ {print $3}' \
    | xargs -r -I{} cp -L {} /out/lib/ \
 && test "$(ls /out/lib | wc -l)" -eq 6 \
 && cp core/VARIABLES.csv /out/VARIABLES.csv \
 && cp /tmp/st/20_prg_takeaway_ld.st /out/takeaway_ld.st

# ---------------------------------------------------------------- stage 3
FROM debian:${DEBIAN_TAG} AS runtime
RUN apt-get update \
 && apt-get install -y --no-install-recommends libstdc++6 procps \
 && rm -rf /var/lib/apt/lists/*
COPY --from=program /out/lib/ /usr/local/lib/
RUN ldconfig
WORKDIR /opt/openplc
COPY --from=program /out/openplc /out/VARIABLES.csv /out/takeaway_ld.st /opt/openplc/
COPY plc/mbconfig.cfg.in plc/entrypoint.sh /opt/openplc/
RUN chmod +x /opt/openplc/entrypoint.sh /opt/openplc/openplc

# 502: Modbus TCP server (HMI / SCADA side)
EXPOSE 502
ENTRYPOINT ["/opt/openplc/entrypoint.sh"]
