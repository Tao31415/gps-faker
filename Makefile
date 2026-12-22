# Build the release binary for the current OS.
# Usage: make [release|test|clean|help]
# Windows requires a POSIX shell (Git Bash / MSYS2 / Cygwin) for make recipes.

BIN := gps
DIST := dist

# Detect host OS: OS=Windows_NT covers native Windows GNU Make, uname covers
# macOS/Linux and Git Bash / MSYS2 / Cygwin on Windows.
ifeq ($(OS),Windows_NT)
  GOOS := windows
else
  UNAME_S := $(shell uname -s 2>/dev/null)
  ifeq ($(UNAME_S),Darwin)
    GOOS := macos
  else ifeq ($(UNAME_S),Linux)
    GOOS := linux
  else ifneq (,$(findstring MINGW,$(UNAME_S))$(findstring MSYS,$(UNAME_S))$(findstring CYGWIN,$(UNAME_S)))
    GOOS := windows
  else
    $(error Unsupported OS: $(UNAME_S))
  endif
endif

UNAME_M := $(shell uname -m 2>/dev/null)
ifeq ($(GOOS),windows)
  ifeq ($(UNAME_M),)
    UNAME_M := $(PROCESSOR_ARCHITECTURE)
  endif
endif

ifeq ($(UNAME_M),arm64)
  GOARCH := arm64
else ifeq ($(UNAME_M),ARM64)
  GOARCH := arm64
else ifeq ($(UNAME_M),aarch64)
  GOARCH := arm64
else ifeq ($(UNAME_M),x86_64)
  GOARCH := x86_64
else ifeq ($(UNAME_M),AMD64)
  GOARCH := x86_64
else
  GOARCH := $(UNAME_M)
endif

# Windows and Linux ship the embedded usbmux server; macOS uses system usbmuxd.
ifeq ($(GOOS),macos)
  CARGO_FEATURES :=
  EXE :=
else
  CARGO_FEATURES := --features embedded-usbmux
  ifeq ($(GOOS),windows)
    EXE := .exe
  else
    EXE :=
  endif
endif

SRC := target/release/$(BIN)$(EXE)
OUT := $(DIST)/$(BIN)-$(GOOS)-$(GOARCH)$(EXE)

.PHONY: all release test clean help

all: release

release:
	cargo build --release $(CARGO_FEATURES)
	mkdir -p $(DIST)
	cp $(SRC) $(OUT)
	@echo "Built $(OUT)"

test:
	cargo test --all-targets $(CARGO_FEATURES)

clean:
	rm -rf $(DIST)

help:
	@echo "make release  - build release binary for $(GOOS)-$(GOARCH) -> $(OUT)"
	@echo "make test     - run tests with $(GOOS) features"
	@echo "make clean    - remove $(DIST)"
