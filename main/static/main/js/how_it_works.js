(function () {

  var container = document.getElementById('hiw-container')
  if (!container) return

  var metricsRaw = container.dataset.metrics
  var metrics    = null

  try {
    metrics = metricsRaw ? JSON.parse(metricsRaw) : null
  } catch (e) {
    metrics = null
  }

  // tab switching
  document.querySelectorAll('.hiw-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      document.querySelectorAll('.hiw-tab').forEach(function (t) { t.classList.remove('active') })
      document.querySelectorAll('.hiw-panel').forEach(function (p) { p.classList.remove('active') })
      tab.classList.add('active')
      var panel = document.getElementById('hiw-panel-' + tab.dataset.tab)
      if (panel) panel.classList.add('active')

      // render charts on first switch to performance tab
      if (tab.dataset.tab === 'performance' && !chartsRendered) {
        renderDashboard()
        chartsRendered = true
      }
    })
  })

  var chartsRendered = false

  var NAVY       = '#0b1f45'
  var NAVY_LIGHT = 'rgba(11,31,69,0.12)'
  var LR_COLOR   = '#3b82f6'
  var RF_COLOR   = '#16a34a'
  var DC_COLOR   = '#f59e0b'
  var ENS_COLOR  = '#8b5cf6'
  var BK_COLOR   = '#ef4444'

  var BASE_FONT = {
    family: 'Inter, system-ui, sans-serif',
    size:   12
  }


  function renderDashboard() {
    if (!metrics) {
      document.getElementById('hiw-no-data').style.display    = ''
      document.getElementById('hiw-dashboard').style.display  = 'none'
      return
    }

    renderCards()
    renderRpsChart()
    renderF1Chart()
    renderConfusionMatrix('hiw-cm-lr', metrics.confusion_matrix.lr, metrics.confusion_matrix.labels)
    renderConfusionMatrix('hiw-cm-rf', metrics.confusion_matrix.rf, metrics.confusion_matrix.labels)
    renderFeatureImportanceChart('hiw-fi-rf-chart', metrics.feature_importance.rf, RF_COLOR)
    renderFeatureImportanceChart('hiw-fi-lr-chart', metrics.feature_importance.lr, LR_COLOR)
  }


  function renderCards() {
    document.getElementById('hiw-lr-acc').textContent = metrics.accuracy.lr.toFixed(1) + '%'
    document.getElementById('hiw-rf-acc').textContent = metrics.accuracy.rf.toFixed(1) + '%'
    document.getElementById('hiw-lr-rps').textContent = metrics.rps.full_test.lr_rps.toFixed(4)
    document.getElementById('hiw-rf-rps').textContent = metrics.rps.full_test.rf_rps.toFixed(4)
  }


  function renderRpsChart() {
    var ft  = metrics.rps.full_test
    var wo  = metrics.rps.with_odds

    // build two datasets: full test set and odds-matched subset
    var labels   = ['Dixon-Coles', 'Logistic Regression', 'Random Forest', 'Ensemble']
    var fullData = [ft.dc_rps, ft.lr_rps, ft.rf_rps, ft.ensemble_rps]

    var datasets = [
      {
        label:           'Full test set (' + ft.n.toLocaleString() + ' matches)',
        data:            fullData,
        backgroundColor: [DC_COLOR, LR_COLOR, RF_COLOR, ENS_COLOR].map(function (c) { return c + 'cc' }),
        borderColor:     [DC_COLOR, LR_COLOR, RF_COLOR, ENS_COLOR],
        borderWidth:     1,
        borderRadius:    4,
      }
    ]

    // add bookmaker subset if available
    if (wo) {
      labels.push('Bookmaker')
      datasets[0].data.push(null)
      datasets[0].backgroundColor.push('transparent')
      datasets[0].borderColor.push('transparent')

      datasets.push({
        label:           'Odds-matched subset (' + wo.n.toLocaleString() + ' matches)',
        data:            [wo.dc_rps, wo.lr_rps, wo.rf_rps, wo.ensemble_rps, wo.bookie_rps],
        backgroundColor: [DC_COLOR, LR_COLOR, RF_COLOR, ENS_COLOR, BK_COLOR].map(function (c) { return c + '66' }),
        borderColor:     [DC_COLOR, LR_COLOR, RF_COLOR, ENS_COLOR, BK_COLOR],
        borderWidth:     1,
        borderRadius:    4,
      })
    }

    new Chart(document.getElementById('hiw-rps-chart'), {
      type: 'bar',
      data: { labels: labels, datasets: datasets },
      options: {
        responsive:          true,
        maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: NAVY, font: BASE_FONT, boxWidth: 12, padding: 14 } },
          tooltip: {
            callbacks: {
              label: function (ctx) {
                if (ctx.raw === null) return ''
                return ' ' + ctx.dataset.label.split('(')[0].trim() + ': ' + ctx.raw.toFixed(4)
              }
            }
          }
        },
        scales: {
          x: {
            ticks: { color: NAVY, font: BASE_FONT },
            grid:  { color: NAVY_LIGHT }
          },
          y: {
            ticks: {
              color:    NAVY,
              font:     BASE_FONT,
              callback: function (v) { return v.toFixed(3) }
            },
            grid:  { color: NAVY_LIGHT },
            title: { display: true, text: 'RPS (lower is better)', color: '#5a6a85', font: BASE_FONT }
          }
        }
      }
    })
  }


  function renderF1Chart() {
    var f1 = metrics.f1
    var labelMap = { H: 'Home Win', D: 'Draw', A: 'Away Win' }
    var labels   = ['Home Win', 'Draw', 'Away Win']
    var keys     = ['H', 'D', 'A']

    new Chart(document.getElementById('hiw-f1-chart'), {
      type: 'bar',
      data: {
        labels: labels,
        datasets: [
          {
            label:           'Logistic Regression',
            data:            keys.map(function (k) { return f1.lr[k] }),
            backgroundColor: LR_COLOR + 'cc',
            borderColor:     LR_COLOR,
            borderWidth:     1,
            borderRadius:    4,
          },
          {
            label:           'Random Forest',
            data:            keys.map(function (k) { return f1.rf[k] }),
            backgroundColor: RF_COLOR + 'cc',
            borderColor:     RF_COLOR,
            borderWidth:     1,
            borderRadius:    4,
          }
        ]
      },
      options: {
        responsive:          true,
        maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: NAVY, font: BASE_FONT, boxWidth: 12, padding: 14 } },
          tooltip: {
            callbacks: {
              label: function (ctx) {
                return ' ' + ctx.dataset.label + ': ' + ctx.raw.toFixed(3)
              }
            }
          }
        },
        scales: {
          x: { ticks: { color: NAVY, font: BASE_FONT }, grid: { color: NAVY_LIGHT } },
          y: {
            min:   0,
            max:   1,
            ticks: { color: NAVY, font: BASE_FONT, callback: function (v) { return v.toFixed(1) } },
            grid:  { color: NAVY_LIGHT },
            title: { display: true, text: 'F1 Score', color: '#5a6a85', font: BASE_FONT }
          }
        }
      }
    })
  }


  function renderConfusionMatrix(containerId, matrix, labels) {
    var container = document.getElementById(containerId)
    if (!container) return

    // find max value for normalising cell background intensity
    var max = 0
    matrix.forEach(function (row) {
      row.forEach(function (v) { if (v > max) max = v })
    })

    var labelMap = { H: 'Home', D: 'Draw', A: 'Away' }

    var html = '<table class="hiw-cm-table"><thead><tr><th></th>'
    labels.forEach(function (l) {
      html += '<th>Pred ' + (labelMap[l] || l) + '</th>'
    })
    html += '</tr></thead><tbody>'

    matrix.forEach(function (row, i) {
      html += '<tr><th>Act ' + (labelMap[labels[i]] || labels[i]) + '</th>'
      row.forEach(function (v) {
        var alpha = max > 0 ? (v / max) * 0.65 : 0
        var bg    = 'background:rgba(11,31,69,' + alpha.toFixed(3) + ')'
        var color = alpha > 0.4 ? 'color:#ffffff' : 'color:var(--text)'
        html += '<td style="' + bg + ';' + color + '">' + v.toLocaleString() + '</td>'
      })
      html += '</tr>'
    })

    html += '</tbody></table>'
    html += '<p class="hiw-cm-axis-label">Rows = actual outcome &nbsp;|&nbsp; Columns = predicted outcome</p>'
    container.innerHTML = html
  }


  function renderFeatureImportanceChart(canvasId, fi, color) {
    var names  = fi.names.slice()
    var scores = fi.scores.slice()

    new Chart(document.getElementById(canvasId), {
      type: 'bar',
      data: {
        labels: names,
        datasets: [{
          data:            scores,
          backgroundColor: color + 'cc',
          borderColor:     color,
          borderWidth:     1,
          borderRadius:    4,
        }]
      },
      options: {
        indexAxis:           'y',
        responsive:          true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: function (ctx) { return ' ' + ctx.raw.toFixed(4) }
            }
          }
        },
        scales: {
          x: {
            ticks: { color: NAVY, font: BASE_FONT },
            grid:  { color: NAVY_LIGHT }
          },
          y: {
            ticks: { color: NAVY, font: { family: BASE_FONT.family, size: 11 } },
            grid:  { color: NAVY_LIGHT }
          }
        }
      }
    })
  }

}())