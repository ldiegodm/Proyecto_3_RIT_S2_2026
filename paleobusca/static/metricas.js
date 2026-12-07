// Graficos de la pagina de metricas (Chart.js 4). Los datos vienen en window.DATOS_METRICAS
// (el mismo JSON que /metricas/datos.json).
(function () {
  var d = window.DATOS_METRICAS;
  if (!d || !window.Chart) return;

  var COLORES = ['#a4521f', '#4c6a3c', '#3f6e8c', '#c08a3e', '#7d4a6a', '#6d6357'];
  // P2 (indice base) con el acento de la aplicacion; P1 y P3 con colores bien distintos
  var COLOR_PERFIL = { p1_base: '#3f6e8c', p2_stemming: '#a4521f', p3_completo: '#4c6a3c' };
  var NOMBRES = window.NOMBRES_PERFIL || {};
  function nombre(p) { return NOMBRES[p] || p; }
  function colorPerfil(p, i) { return COLOR_PERFIL[p] || color(i); }
  var css = getComputedStyle(document.documentElement);
  Chart.defaults.font.family = css.getPropertyValue('--sans').trim() || 'system-ui, sans-serif';
  Chart.defaults.color = css.getPropertyValue('--tinta-suave').trim() || '#555';
  Chart.defaults.maintainAspectRatio = false;

  function color(i, alfa) {
    var c = COLORES[i % COLORES.length];
    if (alfa === undefined) return c;
    var r = parseInt(c.substr(1, 2), 16), g = parseInt(c.substr(3, 2), 16), b = parseInt(c.substr(5, 2), 16);
    return 'rgba(' + r + ',' + g + ',' + b + ',' + alfa + ')';
  }
  function fijo(v) { return v === null || v === undefined ? null : Math.round(v * 1000) / 1000; }
  var escala01 = { min: 0, max: 1, ticks: { stepSize: 0.2 } };

  // 1. Metricas promedio por perfil (barras agrupadas)
  var claves = ['p_k', 'ap', 'ndcg', 'rr', 'recall'];
  var etiquetas = [d.nombres.p_k, 'MAP', d.nombres.ndcg, 'MRR', d.nombres.recall];
  new Chart(document.getElementById('g-perfiles'), {
    type: 'bar',
    data: {
      labels: etiquetas,
      datasets: d.perfiles.map(function (p, i) {
        return { label: nombre(p), backgroundColor: colorPerfil(p, i), borderRadius: 4,
                 data: claves.map(function (c) { return fijo(d.resumen[p][c]); }) };
      })
    },
    options: { scales: { y: escala01 }, plugins: { legend: { position: 'bottom' } } }
  });

  // 2. P@k para k = 1..K
  var ks = []; for (var i = 1; i <= d.k; i++) ks.push(i);
  new Chart(document.getElementById('g-pk'), {
    type: 'line',
    data: {
      labels: ks,
      datasets: d.perfiles.map(function (p, i) {
        return { label: nombre(p), borderColor: colorPerfil(p, i), backgroundColor: colorPerfil(p, i), tension: 0.2,
                 data: (d.resumen[p].p_en || []).map(fijo) };
      })
    },
    options: { scales: { y: escala01, x: { title: { display: true, text: 'k (posición)' } } },
               plugins: { legend: { position: 'bottom' } } }
  });

  // 3. Curva precision-recall interpolada en 11 puntos
  new Chart(document.getElementById('g-11'), {
    type: 'line',
    data: {
      labels: [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1],
      datasets: d.perfiles.map(function (p, i) {
        return { label: nombre(p), borderColor: colorPerfil(p, i), backgroundColor: colorPerfil(p, i), fill: false,
                 stepped: false, data: (d.resumen[p].curva11 || []).map(fijo) };
      })
    },
    options: { scales: { y: Object.assign({ title: { display: true, text: 'precisión' } }, escala01),
                         x: { title: { display: true, text: 'recall (relativo)' } } },
               plugins: { legend: { position: 'bottom' } } }
  });

  // 4. AP por consulta y perfil (barras horizontales)
  var textos = [];
  d.por_consulta.forEach(function (f) { if (textos.indexOf(f.texto) < 0) textos.push(f.texto); });
  new Chart(document.getElementById('g-consultas'), {
    type: 'bar',
    data: {
      labels: textos,
      datasets: d.perfiles.map(function (p, i) {
        return { label: nombre(p), backgroundColor: colorPerfil(p, i), borderRadius: 3,
                 data: textos.map(function (t) {
                   var f = d.por_consulta.find(function (x) { return x.texto === t && x.perfil === p; });
                   return f ? fijo(f.ap) : null;
                 }) };
      })
    },
    options: { indexAxis: 'y', scales: { x: escala01 }, plugins: { legend: { position: 'bottom' } } }
  });

  // 5. Juicios por dia
  var dias = d.uso.por_dia;
  new Chart(document.getElementById('g-dias'), {
    type: 'bar',
    data: { labels: dias.map(function (x) { return x[0]; }),
            datasets: [{ label: 'juicios por día', backgroundColor: css.getPropertyValue('--acento').trim() || color(0), borderRadius: 4,
                         data: dias.map(function (x) { return x[1]; }) }] },
    options: { plugins: { legend: { display: false }, title: { display: true, text: 'Juicios por día' } },
               scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } }
  });
})();
