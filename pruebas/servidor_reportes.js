// La plantilla se ejecuta con objetos de prueba. Todas las llamadas a Drive son simuladas.
const fs = require("fs");
const vm = require("vm");
const path = require("path");
const assert = require("assert");
let key, opened = 0;
const response = value => ({value, setMimeType() { return this; }});
const sandbox = {
    ContentService: {createTextOutput: response, MimeType: {TEXT: "text", JSON: "json"}},
    PropertiesService: {getScriptProperties() { return {getProperty: name => name === "OWEN_REPORT_KEY" && key}; }},
    DriveApp: {getFoldersByName() {
        opened++;
        return {hasNext: () => true, next: () => ({getFiles: () => ({hasNext: () => false})})};
    }}
};
const source = fs.readFileSync(path.join(__dirname, "../training/servidor_reportes/Codigo.gs"), "utf8");
vm.runInNewContext(source, sandbox);
function post(clave) {
    return sandbox.doPost({postData: {contents: JSON.stringify({operacion: "descargar", clave})}}).value;
}
assert.strictEqual(JSON.parse(post("ficticio")).ok, false);
key = "ficticio";
assert.strictEqual(JSON.parse(sandbox.doGet({parameter: {clave: key}}).value).ok, false);
assert.strictEqual(JSON.parse(post("otra")).ok, false);
assert.strictEqual(opened, 0);
assert.strictEqual(post(key), "");
assert.strictEqual(opened, 1);
