// Puts strata-react's icon folder (`dist/pictures`, one SVG per Noto emoji and Lucide icon) in the app's public folder,
// so Vite serves it at /pictures/ with the rest of the app. One folder, copied whole: the app keeps no list of icons,
// and the copy is gitignored because it is a build product of the package (npm ci brings it back).
import { cpSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";

const web = fileURLToPath(new URL("..", import.meta.url));
rmSync(`${web}public/pictures`, { recursive: true, force: true });
cpSync(`${web}node_modules/strata-react/dist/pictures`, `${web}public/pictures`, { recursive: true });
console.log("public/pictures copied from strata-react");
