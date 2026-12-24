import { copyFile, readdir } from "node:fs/promises";
import { run } from "@tauri-apps/cli";

// Un seul dessin pour le compagnon et le site, qui se construisent indépendamment.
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
