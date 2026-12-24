# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

# Builds an app release on the release runner: Jolla's Platform SDK with the
# targets for all three architectures, plus what release:deploy needs. Used by
# scripts/app-runner.sh (docs/releasing.md, "CI").
#
# The base is the community packaging of the SDK that Whisperfish and
# github-sfos-build rely on, fixed by digest. Another SDK version is another
# digest here and another SAILFISH_SDK_TARGET.
FROM docker.io/coderus/sailfishos-platform-sdk:5.1.0.11@sha256:31ba115546972af3630f4690acc204a4e09701358ae39be1883ca70e0eadda86

# The image's user; the SDK's tools expect it.
USER mersdk
ENV HOME=/home/mersdk USER=mersdk
WORKDIR /home/mersdk

# Some checks of the apps run cmake outside the targets, and
# rpm-payload-check.py reads zstd payloads through the command.
RUN sudo zypper --non-interactive install cmake make zstd \
    && sudo rm -rf /var/cache/zypp/*

# The apps' tasks run through mise; its static build does without the 64-bit
# libraries the SDK image does not have.
ARG MISE_VERSION=2026.11.10
ARG MISE_SHA256=ae1f7752483862f46f6eb0ffa58d3bdec8d5af8da78d98b0df477466747cba2b
RUN curl --proto '=https' --tlsv1.2 -sSfLo mise \
        "https://github.com/jdx/mise/releases/download/v$MISE_VERSION/mise-v$MISE_VERSION-linux-x64-musl" \
    && echo "$MISE_SHA256  mise" | sha256sum -c - \
    && sudo install -m 755 mise /usr/local/bin/mise \
    && rm mise

# The toolchain of an app with a Rust core, in the version its
# rust-toolchain.toml pins (scripts/rust-version.sh); engine-cargo.sh looks for
# it here. The SDK is a 32-bit userland, hence the i686 host; rustup-init needs
# libatomic, which the image lacks.
ARG RUST_VERSION=
ARG RUSTUP_VERSION=1.29.4
ARG RUSTUP_SHA256=09a2d27c8ff885f355a83bf66cd1a40954db00515a6951dc47fae9512a3f9f78
RUN if [ -n "$RUST_VERSION" ]; then \
        sudo zypper --non-interactive install libatomic \
        && sudo rm -rf /var/cache/zypp/* \
        && curl --proto '=https' --tlsv1.2 -sSfo rustup-init \
            "https://static.rust-lang.org/rustup/archive/$RUSTUP_VERSION/i686-unknown-linux-gnu/rustup-init" \
        && echo "$RUSTUP_SHA256  rustup-init" | sha256sum -c - \
        && chmod +x rustup-init \
        && ./rustup-init -y --no-modify-path --profile minimal \
            --default-host i686-unknown-linux-gnu --default-toolchain "$RUST_VERSION" \
            --target aarch64-unknown-linux-gnu,armv7-unknown-linux-gnueabihf \
        && rm rustup-init; \
    fi

# This container is the build engine: the apps' scripts call sfdk as on a
# developer's machine, and the stand-in runs the command on the spot.
COPY sfdk /opt/sailfish-sdk/bin/sfdk

# The BuildRequires of the app's .spec (cmake brings the Python that package
# checks inside a target use). Last, because it differs per app.
ARG BUILD_REQUIRES
RUN for arch in aarch64 armv7hl i486; do \
        sb2 -t "SailfishOS-5.1.0.11-$arch" -m sdk-install -R zypper --non-interactive install \
            $BUILD_REQUIRES || exit 1; \
        sudo rm -rf "/srv/mer/targets/SailfishOS-5.1.0.11-$arch/var/cache/zypp/"*; \
    done

# The SDK's own Python and cmake instead of the apps' [tools], which have no
# build for this 32-bit userland.
ENV SAILFISH_SDK_PATH=/opt/sailfish-sdk \
    SAILFISH_SDK_TARGET=SailfishOS-5.1.0.11-i486 \
    MISE_TRUSTED_CONFIG_PATHS=/home/mersdk/src \
    MISE_TASK_RUN_AUTO_INSTALL=false \
    MISE_DISABLE_TOOLS=python,cmake,go
