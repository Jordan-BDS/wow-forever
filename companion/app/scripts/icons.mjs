import { copyFile, readdir, readFile, writeFile } from "node:fs/promises";
import { run } from "@tauri-apps/cli";
import { PNG } from "pngjs";

// Un seul dessin pour le compagnon, le site et l'addon.
const desktop = "src-tauri/icons";
const source = `${desktop}/source.svg`;
const generated = "src-tauri/gen/icons";
const web = "../../frontend/public";

await run(["icon", source, "--output", generated, "--ios-color", "#0b1424"]);
for (const name of await readdir(generated)) {
  if (/\.(png|ico|icns)$/.test(name)) {
    await copyFile(`${generated}/${name}`, `${desktop}/${name}`);
  }
}
await copyFile(source, `${web}/favicon.svg`);
await copyFile(`${generated}/ios/AppIcon-60x60@3x.png`, `${web}/apple-touch-icon.png`);

// WoW charge un TGA 32 bits non compressé. Même ordre de lignes que Feralas.tga,
// origine en bas à gauche et quatre canaux BGRA avec huit bits d'alpha.
const { width, height, data } = PNG.sync.read(await readFile(`${generated}/64x64.png`));
if (width !== 64 || height !== 64) throw new Error("Icône du tabard attendue en 64 × 64");
const tga = Buffer.alloc(18 + data.length);
tga[2] = 2;
tga.writeUInt16LE(width, 12);
tga.writeUInt16LE(height, 14);
tga[16] = 32;
tga[17] = 8;
for (let y = 0; y < height; y++) {
  for (let x = 0; x < width; x++) {
    const src = (y * width + x) * 4;
    const dst = 18 + ((height - 1 - y) * width + x) * 4;
    tga[dst] = data[src + 2];
    tga[dst + 1] = data[src + 1];
    tga[dst + 2] = data[src];
    tga[dst + 3] = data[src + 3];
  }
}
await writeFile("../../addon/WoWForeverGuilde/Tabard.tga", tga);
