cask "circuitgen" do
  arch arm: "arm64", intel: "x64"

  version "1.4.1"
  sha256 arm:   "9f4a1c2e89681060de3ee9d42472612ce835f4be08eb9b1be3170f018788947f",
         intel: "37111022472744a8ac7059327643df8de1c5822a6308dd19fdcfd746b4b65aea"

  url "https://github.com/git-ishaan-kumar/circuitgen/releases/download/v#{version}/circuitgen-#{version}-macos-#{arch}-portable.tar.gz"
  name "CircuitGen"
  desc "CLI for generating circuit schematics from text descriptions or netlists"
  homepage "https://git-ishaan-kumar.github.io/circuitgen/"

  binary "circuitgen-#{version}-macos-#{arch}/circuit"

  caveats "macOS may warn about or block CircuitGen on first launch. See the Download page for other options."
end
