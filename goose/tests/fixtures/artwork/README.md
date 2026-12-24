Synthetic, redistributable fixtures; no game artwork.

- The 4×4 DDS files exercise masked RGBA, DXGI raw layouts, legacy DXT1/3/4/5, sRGB BC3 and BC7. Each has a known constant pixel value.
- The 7×5 `odd_*` DDS files use nonuniform color/alpha and dimensions not divisible by four. The matching `.rgba` files are their expected row-major RGBA8 pixels, independently decoded with Pillow.
- `prism.index.bin` is a synthetic Bundles2 index. Its only virtual file is `Art/Textures/Interface/2D/2DArt/UIImages/InGame/SmartHover/GemHoverImage/GemHoverImagePrism.dds`. `prism.bundle.bin` contains that same 7×5 BC3 texture, not an actual client asset.
- `Prism.wiki` and `Cold_ Prism.wiki` are the original exporter's numbered wiki output on the synthetic Prism tables from the CLI replay suite with this index. The former variant requires review, the latter does not. PNG comparisons use decoded pixels, not compression bytes.
