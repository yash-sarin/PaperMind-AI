import { readFile } from "node:fs/promises";
import * as nodeModule from "node:module";
import { join } from "node:path";

export const dynamic = "force-static";

export async function GET() {
    // Resolve the worker against React-PDF's PDF.js version, even when npm
    // installs a different pdfjs-dist version at the workspace root.
    // Keep this as a Node resolution during prerendering. Webpack rewrites
    // direct createRequire calls and cannot evaluate the installed package path.
    const createRequire: typeof nodeModule.createRequire = Reflect.get(nodeModule, "createRequire");
    const projectRequire = createRequire(join(process.cwd(), "package.json"));
    const viewerRequire = createRequire(projectRequire.resolve("react-pdf"));
    const worker = await readFile(viewerRequire.resolve("pdfjs-dist/build/pdf.worker.min.mjs"));
    return new Response(new Uint8Array(worker), {
        headers: { "Content-Type": "text/javascript; charset=utf-8" },
    });
}
