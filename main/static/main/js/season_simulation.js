(function () {

  var container = document.getElementById('ss-container')
  if (!container) return

  var streamUrl      = container.dataset.streamUrl
  var MAX_SIMS       = parseInt(container.dataset.maxSimulations)
  var standingsUrl   = container.dataset.standingsUrl

  // dom references
  var form           = document.getElementById('ss-form')
  var runBtn         = document.getElementById('ss-run-btn')
  var errorBanner    = document.getElementById('ss-error-banner')
  var progressSec    = document.getElementById('ss-progress-section')
  var statusMsg      = document.getElementById('ss-status-msg')
  var simCounter     = document.getElementById('ss-sim-counter')
  var progressFill   = document.getElementById('ss-progress-fill')
  var resultsSec     = document.getElementById('ss-results-section')
  var resultsDesc    = document.getElementById('ss-results-description')
  var avgTbody       = document.getElementById('ss-avg-tbody')
  var qualTbody      = document.getElementById('ss-qual-tbody')
  var matrixTable    = document.getElementById('ss-matrix-table')
  var teamSelector   = document.getElementById('ss-team-selector')
  var eclTh          = document.getElementById('ss-ecl-th')
  var standingsSec   = document.getElementById('ss-standings-section')
  var standingsDesc  = document.getElementById('ss-standings-description')
  var standingsTbody = document.getElementById('ss-standings-tbody')
  var fromMwSelect   = document.getElementById('ss-from-matchweek')

  var activeSource   = null
  var deductions = {}
  var pointsChart    = null
  var chartData      = null  // points_distribution from complete event
  var teamsData      = null  // ordered teams list

  var teamsUrl       = container.dataset.teamsUrl
  var deductionToggle = document.getElementById('ss-deduction-toggle')
  var deductionSection = document.getElementById('ss-deduction-section')
  var deductionChevron = document.getElementById('ss-deduction-chevron')
  var deductionTeamEl  = document.getElementById('ss-deduction-team')
  var deductionValueEl = document.getElementById('ss-deduction-value')
  var deductionAddBtn  = document.getElementById('ss-deduction-add')
  var deductionListEl  = document.getElementById('ss-deduction-list')

  // 20 distinct colours assigned to teams in sorted order
  var CHART_COLORS = [
    '#e74c3c', '#3498db', '#2ecc71', '#f1c40f', '#9b59b6',
    '#1abc9c', '#e67e22', '#e91e63', '#00bcd4', '#8bc34a',
    '#ff5722', '#607d8b', '#673ab7', '#009688', '#ffc107',
    '#795548', '#03a9f4', '#4caf50', '#ff9800', '#9c27b0'
  ]

  // returns the chart colour for a team based on its index in the sorted teams list
  function colorForTeam(team) {
    var idx = teamsData ? teamsData.indexOf(team) : 0
    return CHART_COLORS[idx % CHART_COLORS.length]
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
  }

  function resetUi() {
    runBtn.disabled    = false
    runBtn.textContent = 'Run Simulation'
  }

  function showError(msg) {
    errorBanner.textContent   = msg
    errorBanner.style.display = ''
  }

  // avg league table
  function renderAvgTable(avgTable, eclEligible) {
    var nTeams = avgTable.length
    avgTbody.innerHTML = avgTable.map(function (row, idx) {
      var pos  = idx + 1
      var zone = getZoneClass(pos, nTeams, eclEligible)
      return (
        '<tr class="' + zone + '">' +
        '<td class="tbl-cell-sm">' + pos + '</td>' +
        '<td>' + teamBadge(row.team) + '</td>' +
        '<td class="tbl-cell-sm">' + row.avg_wins + '</td>' +
        '<td class="tbl-cell-sm">' + row.avg_draws + '</td>' +
        '<td class="tbl-cell-sm">' + row.avg_losses + '</td>' +
        '<td class="tbl-cell-sm">' + row.avg_goals_for + '</td>' +
        '<td class="tbl-cell-sm">' + row.avg_goals_against + '</td>' +
        '<td class="tbl-cell-sm">' + row.avg_goal_difference + '</td>' +
        '<td class="tbl-cell-sm tbl-pts">' + row.avg_points + '</td>' +
        '</tr>'
      )
    }).join('')
  }

  // returns the css zone class for a position in the league table
  function getZoneClass(pos, nTeams, eclEligible) {
    if (pos === 1)                   return 'zone-title'
    if (pos <= 4)                    return 'zone-ucl'
    if (pos <= 6)                    return 'zone-el'
    if (pos === 7 && eclEligible)    return 'zone-ecl'
    if (pos > nTeams - 3)            return 'zone-rel'
    return ''
  }

  // qualification probabilities table
  function renderQualTable(probabilities, avgTable, eclEligible) {
    // show or hide the uecl column depending on the season
    eclTh.style.display = eclEligible ? '' : 'none'

    qualTbody.innerHTML = avgTable.map(function (row) {
      var t    = row.team
      var prob = probabilities[t]

      return (
        '<tr>' +
        '<td style="text-align:left">' + teamBadge(t) + '</td>' +
        qualCell(prob.title_pct,     'qual-cell-title') +
        qualCell(prob.ucl_pct,       'qual-cell-ucl') +
        qualCell(prob.el_pct,        'qual-cell-el') +
        (eclEligible ? qualCell(prob.ecl_pct, 'qual-cell-ecl') : '<td style="display:none"></td>') +
        qualCell(prob.relegated_pct, 'qual-cell-rel') +
        '</tr>'
      )
    }).join('')
  }

  // rgb values for each qualification column
  var QUAL_COLORS = {
    'qual-cell-title': '234,179,8',
    'qual-cell-ucl':   '59,130,246',
    'qual-cell-el':    '249,115,22',
    'qual-cell-ecl':   '22,163,74',
    'qual-cell-rel':   '185,28,28'
  }

  // renders a single probability cell with opacity scaling with the percentage
  function qualCell(pct, colorClass) {
    if (pct < 0.01) {
      return '<td style="color:var(--grey-2);font-variant-numeric:tabular-nums">0%</td>'
    }
    var display = pct < 0.05 ? '<0.1%' : pct.toFixed(1) + '%'
    var rgb     = QUAL_COLORS[colorClass]
    var alpha   = (0.10 + (pct / 100) * 0.65).toFixed(3)
    var bg      = 'background:rgba(' + rgb + ',' + alpha + ');'
    return (
      '<td style="' + bg + 'font-variant-numeric:tabular-nums;color:var(--text)">' +
      display +
      '</td>'
    )
  }

  // position probability matrix
  function renderMatrix(positionMatrix, avgTable) {
    var nTeams = avgTable.length

    // find the global max percentage so heat map can be scaled
    var maxPct = 0
    avgTable.forEach(function (row) {
      var teamMatrix = positionMatrix[row.team]
      for (var pos = 1; pos <= nTeams; pos++) {
        if (teamMatrix[pos] > maxPct) maxPct = teamMatrix[pos]
      }
    })

    // build header row
    var headerCells = '<th></th>'
    for (var pos = 1; pos <= nTeams; pos++) {
      headerCells += '<th>' + pos + '</th>'
    }

    // build data rows
    var bodyRows = avgTable.map(function (row) {
      var t          = row.team
      var teamMatrix = positionMatrix[t]
      var cells      = '<td>' + teamBadge(t) + '</td>'
      for (var p = 1; p <= nTeams; p++) {
        var pct = teamMatrix[p]
        cells += matrixCell(pct, maxPct)
      }
      return '<tr>' + cells + '</tr>'
    }).join('')

    matrixTable.innerHTML = '<thead><tr>' + headerCells + '</tr></thead><tbody>' + bodyRows + '</tbody>'
  }

  // renders a single matrix cell with a heat map background based on pct relative to maxPct
  function matrixCell(pct, maxPct) {
    if (pct === 0) {
      return '<td><span class="matrix-cell-zero">-</span></td>'
    }
    var intensity = maxPct > 0 ? pct / maxPct : 0
    var alpha     = (intensity * 0.75).toFixed(3)
    var bg        = 'rgba(22, 163, 74, ' + alpha + ')'
    return (
      '<td>' +
      '<span class="matrix-cell" style="background:' + bg + ';padding:2px 4px;border-radius:3px">' +
      pct.toFixed(1) + '%' +
      '</span>' +
      '</td>'
    )
  }

  /*
   * points distribution chart
   * checkbox grid lets the user add/remove teams from the line chart
   * chelsea is selected by default
   */
  function buildTeamSelector(teams) {
    teamSelector.innerHTML = teams.map(function (team) {
      var checked = team === 'Chelsea' ? 'checked' : ''
      return (
        '<label class="checkbox-item">' +
        '<input type="checkbox" class="ss-team-cb" value="' + escapeHtml(team) + '" ' + checked + '>' +
        '<span>' + escapeHtml(team) + '</span>' +
        '</label>'
      )
    }).join('')

    // rebuild chart whenever a checkbox changes
    teamSelector.querySelectorAll('.ss-team-cb').forEach(function (cb) {
      cb.addEventListener('change', function () {
        renderChart(chartData, getSelectedTeams())
      })
    })
  }

  function getSelectedTeams() {
    var selected = []
    teamSelector.querySelectorAll('.ss-team-cb:checked').forEach(function (cb) {
      selected.push(cb.value)
    })
    return selected
  }

  // builds or rebuilds the chart.js line chart for the selected teams
  function renderChart(distribution, selectedTeams) {
    if (!distribution) return

    if (pointsChart) {
      pointsChart.destroy()
      pointsChart = null
    }

    if (selectedTeams.length === 0) return

    // collect all points values that appear in any selected teams distribution
    var allPts = {}
    selectedTeams.forEach(function (team) {
      var teamDist = distribution[team] || {}
      Object.keys(teamDist).forEach(function (k) { allPts[k] = true })
    })

    var sortedPts = Object.keys(allPts).map(Number).sort(function (a, b) { return a - b })

    var datasets = selectedTeams.map(function (team) {
      var teamDist   = distribution[team] || {}
      var color      = colorForTeam(team)
      var dataPoints = sortedPts.map(function (p) {
        return { x: p, y: teamDist[String(p)] || 0 }
      })
      return {
        label:           team,
        data:            dataPoints,
        borderColor:     color,
        backgroundColor: color + '18',
        tension:         0.35,
        pointRadius:     selectedTeams.length <= 3 ? 2 : 0,
        borderWidth:     2,
        fill:            false,
      }
    })

    var ctx = document.getElementById('ss-points-chart').getContext('2d')
    pointsChart = new Chart(ctx, {
      type: 'line',
      data: { datasets: datasets },
      options: {
        responsive:          true,
        maintainAspectRatio: false,
        parsing:             false,
        animation:           { duration: 200 },
        interaction:         { mode: 'index', intersect: false },
        scales: {
          x: {
            type:  'linear',
            title: {
              display: true,
              text:    'Points',
              color:   'rgba(255,255,255,0.5)',
              font:    { size: 12 }
            },
            ticks: { color: 'rgba(255,255,255,0.5)', font: { size: 11 } },
            grid:  { color: 'rgba(255,255,255,0.06)' }
          },
          y: {
            title: {
              display: true,
              text:    '% of simulations',
              color:   'rgba(255,255,255,0.5)',
              font:    { size: 12 }
            },
            ticks: {
              color:    'rgba(255,255,255,0.5)',
              font:     { size: 11 },
              callback: function (v) { return v + '%' }
            },
            grid: { color: 'rgba(255,255,255,0.06)' }
          }
        },
        plugins: {
          legend: {
            labels: {
              color:    'rgba(255,255,255,0.75)',
              font:     { size: 12 },
              boxWidth: 14,
              padding:  16
            }
          },
          tooltip: {
            callbacks: {
              label: function (ctx) {
                return ' ' + ctx.dataset.label + ': ' + ctx.parsed.y.toFixed(2) + '%'
              }
            }
          }
        }
      }
    })
  }

  // renders the real standings table before the simulation matchweek
  function renderSeedTable(standings, season, fromMw) {
    if (!standings || standings.length === 0) {
      standingsSec.style.display = 'none'
      return
    }

    var nTeams = standings.length
    standingsDesc.textContent = (
      'Real standings after matchweek ' + (fromMw - 1) + ' of the ' + season + ' season.'
    )

    standingsTbody.innerHTML = standings.map(function (row, idx) {
      var pos  = idx + 1
      var zone = getZoneClass(pos, nTeams, false)
      return (
        '<tr class="' + zone + '">' +
        '<td class="tbl-cell-sm">' + pos + '</td>' +
        '<td>' + teamBadge(row.team) + '</td>' +
        '<td class="tbl-cell-sm">' + row.played + '</td>' +
        '<td class="tbl-cell-sm">' + row.wins + '</td>' +
        '<td class="tbl-cell-sm">' + row.draws + '</td>' +
        '<td class="tbl-cell-sm">' + row.losses + '</td>' +
        '<td class="tbl-cell-sm">' + row.gf + '</td>' +
        '<td class="tbl-cell-sm">' + row.ga + '</td>' +
        '<td class="tbl-cell-sm">' + row.gd + '</td>' +
        '<td class="tbl-cell-sm tbl-pts">' + row.pts + '</td>' +
        '</tr>'
      )
    }).join('')

    standingsSec.style.display = ''
  }

  function loadStandings() {
    var fromMw = parseInt(fromMwSelect.value)
    var season = document.getElementById('ss-season').value

    if (fromMw <= 1) {
      standingsSec.style.display = 'none'
      return
    }

    fetch(standingsUrl + '?season=' + encodeURIComponent(season) + '&from_matchweek=' + fromMw)
      .then(function (res) { return res.json() })
      .then(function (data) { renderSeedTable(data.standings, season, fromMw) })
      .catch(function () { standingsSec.style.display = 'none' })
  }


  // loads teams for the selected season into the deduction team dropdown
  function loadTeamsForDeductions(season) {
    fetch(teamsUrl + '?season=' + encodeURIComponent(season))
      .then(function (res) { return res.json() })
      .then(function (data) {
        deductionTeamEl.innerHTML = '<option value="">Select team...</option>' +
          data.teams.map(function (t) {
            return '<option value="' + escapeHtml(t) + '">' + escapeHtml(t) + '</option>'
          }).join('')
        // remove any deductions for teams not in this season
        Object.keys(deductions).forEach(function (team) {
          if (data.teams.indexOf(team) === -1) {
            delete deductions[team]
          }
        })
        renderDeductionList()
      })
      .catch(function () {})
  }

  // renders the current deductions as removable tags
  function renderDeductionList() {
    var teams = Object.keys(deductions)
    if (teams.length === 0) {
      deductionListEl.innerHTML = ''
      return
    }
    deductionListEl.innerHTML = '<div class="ss-deduction-list">' +
      teams.map(function (team) {
        return (
          '<span class="ss-deduction-tag">' +
          escapeHtml(team) + ' <strong>-' + deductions[team] + ' pts</strong>' +
          '<button type="button" class="ss-deduction-remove" data-team="' + escapeHtml(team) + '">&#10005;</button>' +
          '</span>'
        )
      }).join('') +
      '</div>'

    deductionListEl.querySelectorAll('.ss-deduction-remove').forEach(function (btn) {
      btn.addEventListener('click', function () {
        delete deductions[btn.dataset.team]
        renderDeductionList()
      })
    })
  }


  // form submission opens the sse connection and handles all incoming events
  form.addEventListener('submit', function (e) {
    e.preventDefault()

    if (activeSource) {
      activeSource.close()
      activeSource = null
    }

    var n = parseInt(document.getElementById('ss-n-simulations').value)
    if (isNaN(n) || n < 1 || n > MAX_SIMS) {
      showError('Simulations must be between 1 and ' + MAX_SIMS.toLocaleString() + '.')
      return
    }

    var params = new URLSearchParams()
    params.set('season',          document.getElementById('ss-season').value)
    params.set('n_simulations',   n)
    params.set('from_matchweek',  fromMwSelect.value)

    // serialise deductions as team:value pairs
    Object.keys(deductions).forEach(function (team) {
      params.append('deduction_team', team)
      params.append('deduction_value', deductions[team])
    })

    // reset ui state
    errorBanner.style.display   = 'none'
    resultsSec.style.display    = 'none'
    progressFill.style.width    = '0%'
    progressFill.classList.remove('indeterminate')
    progressSec.style.display   = ''
    statusMsg.textContent       = 'Connecting...'
    simCounter.textContent      = ''
    runBtn.disabled             = true
    runBtn.textContent          = 'Simulating...'

    activeSource = new EventSource(streamUrl + '?' + params.toString())

    activeSource.addEventListener('status', function (e) {
      var data = JSON.parse(e.data)
      statusMsg.textContent = data.message
      if (data.message.indexOf('Loading') !== -1) {
        progressFill.classList.add('indeterminate')
      }
    })

    activeSource.addEventListener('progress', function (e) {
      var data = JSON.parse(e.data)
      progressFill.classList.remove('indeterminate')
      progressFill.style.width = (data.attempted / data.total * 100).toFixed(1) + '%'
      statusMsg.textContent    = 'Simulating...'
      simCounter.textContent   = data.attempted.toLocaleString() + ' of ' + data.total.toLocaleString() + ' simulations'
    })

    activeSource.addEventListener('complete', function (e) {
      var data = JSON.parse(e.data)

      progressFill.classList.remove('indeterminate')
      progressFill.style.width = '100%'
      statusMsg.textContent    = 'Complete'
      simCounter.textContent   = data.n_simulations.toLocaleString() + ' simulations'

      var season      = document.getElementById('ss-season').value
      var fromMw      = parseInt(fromMwSelect.value)
      var eclEligible = data.ecl_eligible
      teamsData       = data.teams
      chartData       = data.points_distribution
      
      var deductionParts = Object.keys(deductions).map(function (t) {
        return t + ' -' + deductions[t] + 'pts'
      })
      var deductionStr = deductionParts.length > 0 ? ' with deductions: ' + deductionParts.join(', ') : ''

      resultsDesc.textContent = fromMw > 1
        ? data.n_simulations.toLocaleString() + ' simulations of the ' + season + ' season from matchweek ' + fromMw + deductionStr
        : data.n_simulations.toLocaleString() + ' simulations of the ' + season + ' season' + deductionStr

      renderAvgTable(data.avg_table, eclEligible)
      renderQualTable(data.probabilities, data.avg_table, eclEligible)
      renderMatrix(data.position_matrix, data.avg_table)
      buildTeamSelector(data.teams)
      renderChart(chartData, getSelectedTeams())

      resultsSec.style.display = ''

      activeSource.close()
      activeSource = null
      resetUi()
    })

    activeSource.addEventListener('scenario_error', function (e) {
      var data = JSON.parse(e.data)
      showError(data.message)
      progressSec.style.display = 'none'
      activeSource.close()
      activeSource = null
      resetUi()
    })

    activeSource.onerror = function () {
      if (!activeSource) return
      showError('Connection lost. Please try again.')
      progressSec.style.display = 'none'
      activeSource.close()
      activeSource = null
      resetUi()
    }
  })

  fromMwSelect.addEventListener('change', loadStandings)
  loadTeamsForDeductions(document.getElementById('ss-season').value)

  // toggle collapsible deduction section
  deductionToggle.addEventListener('click', function () {
    var isOpen = deductionSection.style.display !== 'none'
    deductionSection.style.display = isOpen ? 'none' : ''
    deductionChevron.classList.toggle('open', !isOpen)
  })

  // add a deduction entry
  deductionAddBtn.addEventListener('click', function () {
    var team  = deductionTeamEl.value
    var value = parseInt(deductionValueEl.value)
    if (!team) {
      showError('Please select a team.')
      return
    }
    if (isNaN(value) || value < 1 || value > 100) {
      showError('Deduction must be between 1 and 100.')
      return
    }
    deductions[team] = value
    deductionTeamEl.value  = ''
    deductionValueEl.value = 10
    renderDeductionList()
    errorBanner.style.display = 'none'
  })

  document.getElementById('ss-season').addEventListener('change', function () {
    standingsSec.style.display = 'none'
    loadStandings()
    loadTeamsForDeductions(this.value)
    deductions = {}
    renderDeductionList()
  })

}())