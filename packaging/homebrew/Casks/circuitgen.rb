cask "circuitgen" do
  arch arm: "arm64", intel: "x64"

  version "1.4.0"
  sha256 arm:   "ada170b8787e84532686ac759074ae7165fd87d74d045412b3376ee4e90cec26",
         intel: "7c02992c5b9748198ecc76649563b34ea4b7ec41c4502fee012f019d9ee438a0"

  url "https://github.com/git-ishaan-kumar/circuitgen/releases/download/v#{version}/circuitgen-#{version}-macos-#{arch}-portable.tar.gz"
  name "CircuitGen"
  desc "CLI for generating circuit schematics from text descriptions or netlists"
  homepage "https://git-ishaan-kumar.github.io/circuitgen/"

  binary "circuitgen-#{version}-macos-#{arch}/circuit"

  caveats "macOS may warn about or block CircuitGen on first launch. See the CircuitGen download page for other installation options."
end
