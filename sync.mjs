process.chdir(import.meta.dirname);
import { copyFileSync } from "node:fs";
for (const dir of ["web/app", "mini/src/pages/index"])
  for (const name of ["Guide.tsx", "style.css"])
    copyFileSync("shared/" + name, dir + "/" + name);
