FROM debian@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
      gcc-arm-linux-gnueabi=4:12.2.0-3 \
      gcc-12-arm-linux-gnueabi=12.2.0-14cross1 \
      binutils-arm-linux-gnueabi=2.40-2 \
      libc6-dev-armel-cross=2.36-8cross1 \
    && test "$(arm-linux-gnueabi-gcc -dumpfullversion -dumpversion)" = "12.2.0" \
    && test "$(dpkg-query -W -f='${Version}' gcc-12-arm-linux-gnueabi)" = "12.2.0-14cross1" \
    && rm -rf /var/lib/apt/lists/*

COPY build.sh /usr/local/bin/yi-manual-mode-arm-build
RUN chmod 0755 /usr/local/bin/yi-manual-mode-arm-build

ARG BUILD_SCRIPT_SHA256
LABEL org.yi4k.purpose="manual-mode relocatable ARM object toolchain"
LABEL org.yi4k.source="tools/usb-webcam/manual-mode/arm-build"
LABEL org.opencontainers.image.base.digest="debian@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e"
LABEL org.yi4k.base.image-id="sha256:b1cc73e64d14d8ef890b767427fe0cc67eb4b78ee513cc7166e739f25e2de095"
LABEL org.yi4k.build-script.sha256="${BUILD_SCRIPT_SHA256}"

ENTRYPOINT ["/usr/local/bin/yi-manual-mode-arm-build"]
