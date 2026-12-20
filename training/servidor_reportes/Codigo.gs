/**
 * Recibe los reportes de Owen y los guarda en TU Google Drive.
 *  - Carpeta «Owen reportes»: un archivo .json por reporte.
 *  - Hoja de cálculo «Owen reportes»: un renglón por reporte (fecha, versión, tipo, petición, comentario…).
 *
 * Instalación (una vez):
 *  1. https://script.google.com › Nuevo proyecto › pega este código › Guardar.
 *  2. En Configuración del proyecto, define la propiedad del script OWEN_REPORT_KEY con un secreto único.
 *  3. Implementar › Nueva implementación › tipo «Aplicación web»:
 *       Ejecutar como: Yo · Quién tiene acceso: Cualquier usuario  › Implementar › Autorizar.
 *  4. Usa la URL del despliegue terminada en /exec en el importador.
 * Si cambias el código: Implementar › Gestionar implementaciones › editar › Nueva versión (la URL no cambia).
 */
const CARPETA = 'Owen reportes';
const MAX = 600000;          // bytes por reporte
const MAX_POR_DIA = 3000;    // freno por si alguien abusa de la dirección

function doPost(e) {
  try {
    const body = (e && e.postData && e.postData.contents) || '';
    if (!body || body.length > MAX) return salida({ ok: false, error: 'tamaño' });
    const d = JSON.parse(body);
    if (d && d.operacion === 'descargar') {
      const esperada = PropertiesService.getScriptProperties().getProperty('OWEN_REPORT_KEY');
      if (!esperada || typeof d.clave !== 'string' || d.clave !== esperada) return salida({ ok: false });
      if (d.desde && !/^\d{4}-\d{2}-\d{2}$/.test(d.desde)) return salida({ ok: false });
      return descargar(d.desde);
    }
    if (!d || d.clave !== undefined || d.operacion !== undefined) return salida({ ok: false });
    if (!d.owen || !d.report || typeof d.report !== 'object') return salida({ ok: false, error: 'formato' });
    const lock = LockService.getScriptLock();
    lock.waitLock(20000);
    try {
      const props = PropertiesService.getScriptProperties();
      const hoy = Utilities.formatDate(new Date(), 'GMT', 'yyyy-MM-dd');
      const cuenta = props.getProperty('dia') === hoy ? Number(props.getProperty('cuenta') || 0) : 0;
      if (cuenta >= MAX_POR_DIA) return salida({ ok: false, error: 'limite' });
      props.setProperties({ dia: hoy, cuenta: String(cuenta + 1) });
      const r = d.report;
      const nombre = Utilities.formatDate(new Date(), 'GMT', 'yyyyMMdd-HHmmss') + '-' + (r.kind || 'reporte') + '-' +
        Utilities.getUuid().slice(0, 8) + '.json';
      const archivo = carpeta().createFile(nombre, body, 'application/json');
      hoja().appendRow([new Date(), d.owen, d.qgis || '', d.so || '', d.install || '', r.kind || '', r.mode || '',
        String(r.request || '').slice(0, 500), String(r.comment || '').slice(0, 500), r.correcta ? 'sí' : '',
        archivo.getUrl()]);
    } finally {
      lock.releaseLock();
    }
    return salida({ ok: true });
  } catch (err) {
    return salida({ ok: false, error: 'servicio' });
  }
}

/** GET nunca da acceso a los informes. */
function doGet() {
  return salida({ ok: false });
}

function descargar(fecha) {
  const desde = fecha ? new Date(fecha + 'T00:00:00Z') : new Date(0);
  const lineas = [];
  const it = carpeta().getFiles();
  while (it.hasNext()) {
    const f = it.next();
    if (f.getName().endsWith('.json') && f.getDateCreated() >= desde) {
      lineas.push(f.getBlob().getDataAsString().replace(/\n/g, ' '));
    }
  }
  return ContentService.createTextOutput(lineas.join('\n')).setMimeType(ContentService.MimeType.TEXT);
}

function carpeta() {
  const it = DriveApp.getFoldersByName(CARPETA);
  return it.hasNext() ? it.next() : DriveApp.createFolder(CARPETA);
}

function hoja() {
  const props = PropertiesService.getScriptProperties();
  const id = props.getProperty('hoja');
  if (id) {
    try { return SpreadsheetApp.openById(id).getSheets()[0]; } catch (err) { /* se borró: se crea otra */ }
  }
  const ss = SpreadsheetApp.create(CARPETA);
  DriveApp.getFileById(ss.getId()).moveTo(carpeta());
  const sh = ss.getSheets()[0];
  sh.appendRow(['Fecha', 'Owen', 'QGIS', 'Sistema', 'Instalación', 'Tipo', 'Modo', 'Petición', 'Comentario',
    'Corregido', 'Archivo']);
  sh.setFrozenRows(1);
  props.setProperty('hoja', ss.getId());
  return sh;
}

function salida(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
