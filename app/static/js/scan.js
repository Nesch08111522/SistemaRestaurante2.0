(() => {
  'use strict';
  const root = document.getElementById('smartScan');
  if (!root) return;
  const get = id => document.getElementById(id);
  const form = get('scanForm'), status = get('scanStatus'), video = get('scanVideo');
  let selected = null, stream = null, previewUrl = null, generation = 0, busy = false;
  const dialog = get('scanDialog'), result = get('scanResult');
  const showResult = get('scanShowResult'), submit = get('scanSubmit');
  const submitLabel = submit.textContent;
  function openDialog() { if (!dialog.open) dialog.showModal(); }
  function announce(message) {
    status.textContent = message;
    get('scanDialogStatus').textContent = message;
  }
  get('scanDialogClose').addEventListener('click', () => dialog.close());
  showResult.addEventListener('click', openDialog);
  function stopCamera() {
    generation++;
    if (stream) stream.getTracks().forEach(track => track.stop());
    stream = null; if (video) video.srcObject = null;
    const c = get('scanCamera'); if (c) c.hidden = true;
  }
  async function select(file) {
    if (!file || busy) return;
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || !file.size || file.size > 8 * 1024 * 1024) {
      status.textContent = 'Selecciona JPEG, PNG o WebP de hasta 8 MB.'; return;
    }
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.onload = () => {
      if (busy) { URL.revokeObjectURL(url); return; }
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      previewUrl = url; selected = file;
      get('scanPreview').src = url; get('scanPreview').hidden = false;
      status.textContent = `${file.name} seleccionada. Lista para analizar.`;
      result.replaceChildren(); showResult.hidden = true;
    };
    image.onerror = () => { URL.revokeObjectURL(url); status.textContent = 'El archivo no contiene una imagen legible.'; };
    image.src = url;
  }
  get('scanLibrary')?.addEventListener('change', event => select(event.target.files[0]));
  get('scanCapture')?.addEventListener('change', event => select(event.target.files[0]));
  const dropzone = get('scanDropzone');
  ['dragenter', 'dragover'].forEach(type => dropzone?.addEventListener(type, event => {
    event.preventDefault(); dropzone.classList.add('is-dragging');
  }));
  ['dragleave', 'drop'].forEach(type => dropzone?.addEventListener(type, event => {
    event.preventDefault(); dropzone.classList.remove('is-dragging');
  }));
  dropzone?.addEventListener('drop', event => select(event.dataTransfer?.files[0]));
  const camera = get('scanOpenCamera');
  if (camera) {
    camera.hidden = false;
    camera.addEventListener('click', async () => {
      if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
        status.textContent = 'La cámara del navegador requiere HTTPS y soporte getUserMedia.'; return;
      }
      stopCamera(); const current = generation;
      try {
        const acquired = await navigator.mediaDevices.getUserMedia({video: {facingMode: {ideal: 'environment'}}, audio: false});
        if (current !== generation || document.hidden) { acquired.getTracks().forEach(track => track.stop()); return; }
        stream = acquired; video.srcObject = stream; get('scanCamera').hidden = false; await video.play();
        status.textContent = 'Cámara activa. Captura cuando estés listo.';
      } catch (_) { stopCamera(); status.textContent = 'No se pudo abrir la cámara.'; }
    });
  }
  get('scanCloseCamera')?.addEventListener('click', stopCamera);
  get('scanTake')?.addEventListener('click', () => {
    if (!video.videoWidth || !video.videoHeight) { status.textContent = 'Espera a que la cámara muestre una imagen.'; return; }
    const canvas = document.createElement('canvas');
    const scale = Math.min(1, 2048 / Math.max(video.videoWidth, video.videoHeight));
    canvas.width = Math.round(video.videoWidth * scale); canvas.height = Math.round(video.videoHeight * scale);
    canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(blob => {
      if (blob) select(new File([blob], 'smartscan.jpg', {type: 'image/jpeg'}));
      else status.textContent = 'No se pudo capturar la foto.';
    }, 'image/jpeg', 0.9);
    stopCamera();
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden) stopCamera(); });
  window.addEventListener('pagehide', stopCamera);
  if (form) form.addEventListener('submit', async event => {
    event.preventDefault();
    if (busy) return;
    if (!selected) { status.textContent = 'Selecciona una imagen legible antes de analizar.'; return; }
    busy = true; submit.disabled = true; submit.textContent = 'Analizando…';
    stopCamera();
    result.replaceChildren(); result.setAttribute('aria-busy', 'true');
    get('scanLoading').hidden = false;
    get('scanDialogTitle').textContent = 'Analizando tu foto';
    showResult.hidden = false; showResult.textContent = 'Ver progreso';
    announce('Cargando la foto para analizar el plato…');
    openDialog();
    let slowTimer;
    try {
    const nearby = get('scanNear')?.checked;
    get('scanLat').value = ''; get('scanLng').value = '';
    if (nearby && navigator.geolocation) {
      announce('Solicitando ubicación para ordenar resultados…');
      const location = await new Promise(resolve => navigator.geolocation.getCurrentPosition(
        value => resolve(value.coords), () => resolve(null), {maximumAge: 300000, timeout: 6000}
      ));
      if (location) { get('scanLat').value = location.latitude; get('scanLng').value = location.longitude; }
      else status.textContent = 'No se autorizó la ubicación; mostraremos coincidencias sin distancia.';
    }
    const body = new FormData(form); body.set('photo', selected);
      announce('Analizando la foto y buscando coincidencias en el catálogo…');
      slowTimer = window.setTimeout(() => announce('El análisis sigue en curso. Espera un momento más…'), 12000);
      const response = await fetch(form.action || location.href, {method: 'POST', body, credentials: 'same-origin', headers: {'Accept': 'application/json', 'X-CSRFToken': document.querySelector('meta[name="csrf-token"]')?.content || ''}});
      const contentType = response.headers.get('Content-Type') || '';
      const data = contentType.includes('application/json') ? await response.json().catch(() => null) : null;
      if (!data) throw new Error(`El servidor devolvió una respuesta no válida (${response.status}).`);
      if (!response.ok || data.success !== true) throw new Error(data.error || 'No se completó el análisis.');
      if (!data.html) throw new Error('No se recibió el resultado. Inténtalo nuevamente.');
      if (data.html && result) {
        const parsed = new DOMParser().parseFromString(data.html, 'text/html');
        result.replaceChildren(...parsed.body.childNodes);
      }
      get('scanDialogTitle').textContent = 'Resultado del análisis';
      showResult.textContent = 'Ver resultado';
      announce('Análisis completado. Tu resultado está listo.');
    } catch (error) {
      get('scanDialogTitle').textContent = 'No se pudo completar el análisis';
      showResult.textContent = 'Ver detalle';
      announce(error.message || 'Ocurrió un error. Inténtalo nuevamente.');
    } finally {
      window.clearTimeout(slowTimer);
      busy = false; submit.disabled = false; submit.textContent = submitLabel;
      get('scanLoading').hidden = true; result.setAttribute('aria-busy', 'false');
    }
  });
})();
