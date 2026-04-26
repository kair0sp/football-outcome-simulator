(function () {

  // sanitises strings before injecting into html to prevent xss
  function escapeHtml(str) {
    return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  }

  // detect which page is loaded and initialise the appropriate module
  var peContainer = document.getElementById('scenario-container')
  var seContainer = document.getElementById('explorer-container')

  if (peContainer) { runProbabilityExplorer(peContainer) }
  if (seContainer)  { runScenarioExplorer(seContainer) }


  // PROBABILITY EXPLORER

  function runProbabilityExplorer(container) {

    // dom references
    var scenarioTypeEl   = document.getElementById('scenario_type')
    var goalsOperatorEl  = document.getElementById('goals_operator')
    var pointsOperatorEl = document.getElementById('points_operator')
    var form             = document.getElementById('scenario-form')
    var runBtn           = document.getElementById('run-btn')
    var errorBanner      = document.getElementById('error-banner')
    var progressSection  = document.getElementById('progress-section')
    var statusMsg        = document.getElementById('status-msg')
    var simCounter       = document.getElementById('sim-counter')
    var progressFill     = document.getElementById('progress-fill')
    var resultsSection   = document.getElementById('results-section')
    var resultsDesc      = document.getElementById('results-description')
    var resultsTbody     = document.getElementById('results-tbody')
    var standingsUrl     = container.dataset.standingsUrl || null
    var peFromMw         = document.getElementById('pe-from-matchweek')
    var peStandingsSec   = document.getElementById('pe-standings-section')
    var peStandingsDesc  = document.getElementById('pe-standings-description')
    var peStandingsTbody = document.getElementById('pe-standings-tbody')

    // stream url and simulation cap injected via data attributes to avoid django template tags in static js
    var streamUrl       = container.dataset.streamUrl
    var MAX_SIMULATIONS = parseInt(container.dataset.maxSimulations)

    // tracks the active sse connection so it can be closed if the user reruns before the previous run finishes
    var activeSource = null

    var activeSource = null

    var latestTableData = null
    var rafPending = false

    function scheduleTableUpdate(tableData) {
      latestTableData = tableData
      if (rafPending) return
      rafPending = true
      requestAnimationFrame(function () {
        updateTable(latestTableData)
        rafPending = false
      })
    }

    // shows only the condition fields relevant to the currently selected scenario type
    function updateScenarioFields() {
      var type = scenarioTypeEl.value
      document.querySelectorAll('.scenario-fields').forEach(function (el) {
        el.style.display = el.id === 'fields-' + type ? '' : 'none'
      })
    }


    function getZoneClass(pos, nTeams) {
      if (pos === 1)           return 'zone-title'
      if (pos <= 4)            return 'zone-ucl'
      if (pos <= 6)            return 'zone-el'
      if (pos > nTeams - 3)   return 'zone-rel'
      return ''
    }


    function renderStandingsTable(standings, season, fromMw) {
      if (!standings || standings.length === 0) {
        peStandingsSec.style.display = 'none'
        return
      }
      peStandingsDesc.textContent = 'Real standings after matchweek ' + (fromMw - 1) + ' of the ' + season + ' season.'
      peStandingsTbody.innerHTML  = standings.map(function (row, idx) {
        var zone = getZoneClass(idx + 1, standings.length)
        return (
          '<tr class="' + zone + '">' +
          '<td>' + (idx + 1) + '</td>' +
          '<td>' + teamBadge(row.team) + '</td>' +
          '<td>' + row.played + '</td>' +
          '<td>' + row.wins + '</td>' +
          '<td>' + row.draws + '</td>' +
          '<td>' + row.losses + '</td>' +
          '<td>' + row.gf + '</td>' +
          '<td>' + row.ga + '</td>' +
          '<td>' + row.gd + '</td>' +
          '<td><strong>' + row.pts + '</strong></td>' +
          '</tr>'
        )
      }).join('')
      peStandingsSec.style.display = ''
    }


    function loadStandings() {
      if (!standingsUrl || !peFromMw || !peStandingsSec) return
      var fromMw = parseInt(peFromMw.value)
      var season = document.getElementById('season').value
      if (fromMw <= 1) {
        peStandingsSec.style.display = 'none'
        return
      }
      fetch(standingsUrl + '?season=' + encodeURIComponent(season) + '&from_matchweek=' + fromMw)
        .then(function (res) { return res.json() })
        .then(function (data) { renderStandingsTable(data.standings, season, fromMw) })
        .catch(function () { peStandingsSec.style.display = 'none' })
    }


    // shows or hides the second threshold input depending on whether the range operator is selected
    function updateRangeFields(operatorEl, threshold2El, andLabelEl) {
      var isRange = operatorEl.value === 'range'
      threshold2El.style.display = isRange ? '' : 'none'
      andLabelEl.style.display   = isRange ? '' : 'none'
    }


    // event listeners for form field visibility
    scenarioTypeEl.addEventListener('change', updateScenarioFields)

    goalsOperatorEl.addEventListener('change', function () {
      updateRangeFields(
        goalsOperatorEl,
        document.getElementById('goals_threshold2'),
        document.getElementById('goals_and_label')
      )
    })

    pointsOperatorEl.addEventListener('change', function () {
      updateRangeFields(
        pointsOperatorEl,
        document.getElementById('points_threshold2'),
        document.getElementById('points_and_label')
      )
    })

    if (peFromMw) {
      peFromMw.addEventListener('change', loadStandings)
    }

    document.getElementById('season').addEventListener('change', function () {
      if (peStandingsSec) peStandingsSec.style.display = 'none'
      loadStandings()
    })

    // collects all relevant form values into a urlsearchparams object to be sent to the stream endpoint
    function collectParams() {
      var type   = scenarioTypeEl.value
      var params = new URLSearchParams()
      params.set('season',        document.getElementById('season').value)
      params.set('n_simulations', document.getElementById('n_simulations').value)
      params.set('scenario_type', type)
      params.set('from_matchweek', peFromMw ? peFromMw.value : '1')
      if (type === 'position') {
        params.set('position_min', document.getElementById('position_min').value)
        params.set('position_max', document.getElementById('position_max').value)
      } else if (type === 'goals') {
        params.set('goal_type',  document.getElementById('goal_type').value)
        params.set('operator',   document.getElementById('goals_operator').value)
        params.set('threshold',  document.getElementById('goals_threshold').value)
        if (goalsOperatorEl.value === 'range') {
          params.set('threshold2', document.getElementById('goals_threshold2').value)
        }
      } else if (type === 'points') {
        params.set('operator',  document.getElementById('points_operator').value)
        params.set('threshold', document.getElementById('points_threshold').value)
        if (pointsOperatorEl.value === 'range') {
          params.set('threshold2', document.getElementById('points_threshold2').value)
        }
      } else if (type === 'streak') {
        params.set('streak_type',   document.getElementById('streak_type').value)
        params.set('streak_length', document.getElementById('streak_length').value)
      }
      return params
    }

    // builds a human readable description of the scenario shown above the results table
    function buildDescription(params) {
      var type     = params.get('scenario_type')
      var n        = parseInt(params.get('n_simulations')).toLocaleString()
      var season   = params.get('season')
      var opLabels = { exact: 'exactly', over: 'more than', under: 'fewer than', range: 'between' }

      if (type === 'position') {
        var min    = params.get('position_min')
        var max    = params.get('position_max')
        var posStr = min === max ? 'position ' + min : 'positions ' + min + ' to ' + max
        return 'Finishing in ' + posStr + ' across ' + n + ' simulations of ' + season
      }
      if (type === 'goals') {
        var op       = params.get('operator')
        var t        = params.get('threshold')
        var t2       = params.get('threshold2')
        var typeStr  = params.get('goal_type') === 'scored' ? 'Scoring' : 'Conceding'
        var rangeStr = op === 'range' ? ' and ' + t2 : ''
        return typeStr + ' ' + opLabels[op] + ' ' + t + rangeStr + ' goals across ' + n + ' simulations of ' + season
      }
      if (type === 'points') {
        var op2      = params.get('operator')
        var t3       = params.get('threshold')
        var t4       = params.get('threshold2')
        var range2   = op2 === 'range' ? ' and ' + t4 : ''
        return 'Accumulating ' + opLabels[op2] + ' ' + t3 + range2 + ' points across ' + n + ' simulations of ' + season
      }
      if (type === 'streak') {
        var streakType   = params.get('streak_type')
        var streakLength = params.get('streak_length')
        return 'Achieving a ' + streakType + ' streak of at least ' + streakLength + ' games across ' + n + ' simulations of ' + season
      }
      return 'Scenario results across ' + n + ' simulations of ' + season
    }

    // re renders the results table from the latest partial data received from the stream
    // bar widths are scaled relative to the highest percentage so visual comparison between teams is easier to see
    function updateTable(tableData) {
      if (!tableData || tableData.length === 0) return
      var maxPct  = Math.max.apply(null, tableData.map(function (r) { return r.percentage }))
      var safeMax = maxPct > 0 ? maxPct : 1
      resultsTbody.innerHTML = tableData.map(function (row, idx) {
        var barWidth = (row.percentage / safeMax * 100).toFixed(1)
        return (
          '<tr>' +
          '<td class="rank-cell">' + (idx + 1) + '</td>' +
          '<td>' + teamBadge(row.team) + '</td>' +
          '<td class="count-cell">' + row.count.toLocaleString() + '</td>' +
          '<td class="pct-cell">' +
            '<div class="pct-bar-wrapper">' +
              '<div class="pct-bar-bg">' +
                '<div class="pct-bar-inner" style="width:' + barWidth + '%"></div>' +
              '</div>' +
              '<span class="pct-text">' + row.percentage.toFixed(2) + '%</span>' +
            '</div>' +
          '</td>' +
          '</tr>'
        )
      }).join('')
    }

    // re enables the run button after a simulation finishes, errors, or is interrupted
    function resetUi() {
      runBtn.disabled    = false
      runBtn.textContent = 'Run Simulation'
    }

    // displays an error message in the error banner
    function showError(msg) {
      errorBanner.textContent   = msg
      errorBanner.style.display = ''
    }

    // form submission handler which validates input, resets ui state, and opens the sse connection
    form.addEventListener('submit', function (e) {
      e.preventDefault()

      // close any existing connection before starting a new one
      if (activeSource) {
        activeSource.close()
        activeSource = null
      }

      // client side validation before sending the request
      var n = parseInt(document.getElementById('n_simulations').value)
      if (isNaN(n) || n < 1 || n > MAX_SIMULATIONS) {
        showError('Simulations must be between 1 and ' + MAX_SIMULATIONS.toLocaleString() + '.')
        return
      }

      var params = collectParams()

      // reset ui to a clean state before the new run begins
      errorBanner.style.display    = 'none'
      resultsSection.style.display = 'none'
      resultsTbody.innerHTML       = ''
      progressFill.style.width     = '0%'
      progressFill.classList.remove('indeterminate')

      progressSection.style.display = ''
      statusMsg.textContent         = 'Connecting...'
      simCounter.textContent        = ''
      resultsDesc.textContent       = buildDescription(params)

      runBtn.disabled    = true
      runBtn.textContent = 'Running...'

      // open the sse connection to the stream endpoint
      activeSource = new EventSource(streamUrl + '?' + params.toString())

      // status events are sent before and during model parameter loading
      // switches to an indeterminate progress bar animation while parameters are being computed
      activeSource.addEventListener('status', function (e) {
        var data = JSON.parse(e.data)
        statusMsg.textContent = data.message
        if (data.message.indexOf('Computing') !== -1) {
          progressFill.classList.add('indeterminate')
        }
      })

      // progress events are sent after each simulation batch, updating the counter and table live
      activeSource.addEventListener('progress', function (e) {
        var data = JSON.parse(e.data)
        progressFill.classList.remove('indeterminate')
        progressFill.style.width     = (data.completed / data.total * 100).toFixed(1) + '%'
        statusMsg.textContent        = 'Simulating...'
        simCounter.textContent       = 'Simulation ' + data.completed.toLocaleString() + ' / ' + data.total.toLocaleString()
        resultsSection.style.display = ''
        scheduleTableUpdate(data.table)
      })

      // complete event is sent after the final batch, fills the bar to 100% and closes the connection
      activeSource.addEventListener('complete', function (e) {
        var data = JSON.parse(e.data)
        progressFill.classList.remove('indeterminate')
        progressFill.style.width     = '100%'
        statusMsg.textContent        = 'Complete'
        simCounter.textContent       = data.total.toLocaleString() + ' simulations completed'
        resultsSection.style.display = ''
        updateTable(data.table)
        activeSource.close()
        activeSource = null
        resetUi()
      })

      // scenario_error events are sent when the backend raises a handled exception
      activeSource.addEventListener('scenario_error', function (e) {
        var data = JSON.parse(e.data)
        showError(data.message)
        progressSection.style.display = 'none'
        activeSource.close()
        activeSource = null
        resetUi()
      })

      // onerror fires on connection level failures such as a dropped network or server crash
      activeSource.onerror = function () {
        if (!activeSource) return
        showError('Connection lost. Please try again.')
        progressSection.style.display = 'none'
        activeSource.close()
        activeSource = null
        resetUi()
      }
    })

  }


  // SCENARIO EXPLORER
  function runScenarioExplorer(container) {

    // stream url, teams ajax url, and simulation cap from data attributes
    var streamUrl       = container.dataset.streamUrl
    var teamsUrl        = container.dataset.teamsUrl
    var MAX_SIMULATIONS = parseInt(container.dataset.maxSimulations)

    // dom references
    var seasonEl        = document.getElementById('se-season')
    var maxSimsEl       = document.getElementById('se-max-simulations')
    var scenarioTypeEl  = document.getElementById('se-scenario-type')
    var form            = document.getElementById('explorer-form')
    var runBtn          = document.getElementById('se-run-btn')
    var errorBanner     = document.getElementById('se-error-banner')
    var notFoundBanner  = document.getElementById('se-not-found-banner')
    var progressSection = document.getElementById('se-progress-section')
    var statusMsg       = document.getElementById('se-status-msg')
    var simCounter      = document.getElementById('se-sim-counter')
    var progressFill    = document.getElementById('se-progress-fill')
    var resultsSection  = document.getElementById('se-results-section')
    var mwSlider        = document.getElementById('se-mw-slider')
    var mwLabel         = document.getElementById('se-mw-label')
    var prevBtn         = document.getElementById('se-prev-mw')
    var nextBtn         = document.getElementById('se-next-mw')
    var activeSource     = null
    var currentMatchweek = 1
    var currentFixtureMw  = 1
    var matchweekTables  = {}
    var fixturesByMw     = {}
    var nTeams      = 20
    var eclEligible = true
    var standingsUrl     = container.dataset.standingsUrl || null
    var seFromMw         = document.getElementById('se-from-matchweek')
    var seStandingsSec   = document.getElementById('se-standings-section')
    var seStandingsDesc  = document.getElementById('se-standings-description')
    var seStandingsTbody = document.getElementById('se-standings-tbody')

    // fetches the 20 teams for the selected season and updates all team selectors
    function loadTeamsForSeason(seasonName) {
      fetch(teamsUrl + '?season=' + encodeURIComponent(seasonName))
        .then(function (r) { return r.json() })
        .then(function (data) { updateTeamSelectors(data.teams) })
        .catch(function () { showError('Failed to load teams for the selected season.') })
    }

    // updates all team dropdowns and checkbox grids with the freshly loaded team list
    function updateTeamSelectors(teams) {
      var optionsHtml = teams.map(function (t) {
        return '<option value="' + escapeHtml(t) + '">' + escapeHtml(t) + '</option>'
      }).join('')

      var checkboxHtml = teams.map(function (t) {
        return (
          '<label class="checkbox-item">' +
          '<input type="checkbox" class="team-checkbox" value="' + escapeHtml(t) + '">' +
          '<span>' + escapeHtml(t) + '</span>' +
          '</label>'
        )
      }).join('')

      // single team dropdowns
      ;['tr-team', 'inv-team', 'tp-team', 'tg-team'].forEach(function (id) {
        var el = document.getElementById(id)
        if (el) el.innerHTML = optionsHtml
      })

      // checkbox grids
      ;['mtr-checkbox-grid', 'rel-checkbox-grid'].forEach(function (id) {
        var el = document.getElementById(id)
        if (el) el.innerHTML = checkboxHtml
      })

      // re attach relegation limit after grid is rebuilt
      attachRelegationLimit()
    }

    // enforces a maximum of 3 selected teams in the relegation checkbox grid
    function attachRelegationLimit() {
      var grid = document.getElementById('rel-checkbox-grid')
      if (!grid) return
      grid.querySelectorAll('.team-checkbox').forEach(function (cb) {
        cb.addEventListener('change', function () {
          var checked = grid.querySelectorAll('.team-checkbox:checked')
          grid.querySelectorAll('.team-checkbox:not(:checked)').forEach(function (unchecked) {
            unchecked.disabled = checked.length >= 3
          })
        })
      })
    }

    // shows only the condition fields relevant to the currently selected scenario type
    function updateScenarioFields() {
      var type = scenarioTypeEl.value
      document.querySelectorAll('.se-scenario-fields').forEach(function (el) {
        el.style.display = el.id === 'se-fields-' + type ? '' : 'none'
      })
    }


    function getZoneClass(pos, nTeams, eclEligible) {
      if (pos === 1)                   return 'zone-title'
      if (pos <= 4)                    return 'zone-ucl'
      if (pos <= 6)                    return 'zone-el'
      if (pos === 7 && eclEligible)    return 'zone-ecl'
      if (pos >= nTeams - 2)           return 'zone-rel'
      return ''
    }


    function renderStandingsTable(standings, season, fromMw) {
      if (!standings || standings.length === 0) {
        seStandingsSec.style.display = 'none'
        return
      }
      seStandingsDesc.textContent = 'Real standings after matchweek ' + (fromMw - 1) + ' of the ' + season + ' season.'
      seStandingsTbody.innerHTML  = standings.map(function (row, idx) {
        var zone = getZoneClass(idx + 1, standings.length, false)
        return (
          '<tr class="' + zone + '">' +
          '<td>' + (idx + 1) + '</td>' +
          '<td>' + teamBadge(row.team) + '</td>' +
          '<td>' + row.played + '</td>' +
          '<td>' + row.wins + '</td>' +
          '<td>' + row.draws + '</td>' +
          '<td>' + row.losses + '</td>' +
          '<td>' + row.gf + '</td>' +
          '<td>' + row.ga + '</td>' +
          '<td>' + row.gd + '</td>' +
          '<td><strong>' + row.pts + '</strong></td>' +
          '</tr>'
        )
      }).join('')
      seStandingsSec.style.display = ''
    }


    function loadStandings() {
      if (!standingsUrl || !seFromMw || !seStandingsSec) return
      var fromMw = parseInt(seFromMw.value)
      var season = seasonEl.value
      if (fromMw <= 1) {
        seStandingsSec.style.display = 'none'
        return
      }
      fetch(standingsUrl + '?season=' + encodeURIComponent(season) + '&from_matchweek=' + fromMw)
        .then(function (res) { return res.json() })
        .then(function (data) { renderStandingsTable(data.standings, season, fromMw) })
        .catch(function () { seStandingsSec.style.display = 'none' })
    }


    // shows or hides the second threshold input depending on whether the range operator is selected
    function updateRangeField(operatorId, threshold2Id, andLabelId) {
      var op     = document.getElementById(operatorId)
      var t2     = document.getElementById(threshold2Id)
      var andLbl = document.getElementById(andLabelId)
      if (!op || !t2 || !andLbl) return
      var isRange          = op.value === 'range'
      t2.style.display     = isRange ? '' : 'none'
      andLbl.style.display = isRange ? '' : 'none'
    }

    // collects all form values into a urlsearchparams object to be sent to the stream endpoint
    function collectParams() {
      var type   = scenarioTypeEl.value
      var params = new URLSearchParams()
      params.set('season',          seasonEl.value)
      params.set('max_simulations', maxSimsEl.value)
      params.set('scenario_type',   type)
      params.set('from_matchweek', seFromMw ? seFromMw.value : '1')

      if (type === 'team_record') {
        params.set('team',      document.getElementById('tr-team').value)
        params.set('record',    document.getElementById('tr-record').value)
        params.set('operator',  document.getElementById('tr-operator').value)
        params.set('threshold', document.getElementById('tr-threshold').value)
        var t2 = document.getElementById('tr-threshold2')
        if (t2 && t2.style.display !== 'none') params.set('threshold2', t2.value)

      } else if (type === 'multi_team_record') {
        var checked = Array.from(
          document.querySelectorAll('#mtr-checkbox-grid .team-checkbox:checked')
        ).map(function (cb) { return cb.value })
        params.set('teams',     checked.join(','))
        params.set('record',    document.getElementById('mtr-record').value)
        params.set('operator',  document.getElementById('mtr-operator').value)
        params.set('threshold', document.getElementById('mtr-threshold').value)
        var t2m = document.getElementById('mtr-threshold2')
        if (t2m && t2m.style.display !== 'none') params.set('threshold2', t2m.value)

      } else if (type === 'relegation') {
        var relChecked = Array.from(
          document.querySelectorAll('#rel-checkbox-grid .team-checkbox:checked')
        ).map(function (cb) { return cb.value })
        params.set('teams', relChecked.join(','))

      } else if (type === 'invincible') {
        params.set('team', document.getElementById('inv-team').value)

      } else if (type === 'team_points') {
        params.set('team',      document.getElementById('tp-team').value)
        params.set('operator',  document.getElementById('tp-operator').value)
        params.set('threshold', document.getElementById('tp-threshold').value)
        var t2tp = document.getElementById('tp-threshold2')
        if (t2tp && t2tp.style.display !== 'none') params.set('threshold2', t2tp.value)
          
      } else if (type === 'team_goals') {
        params.set('team',      document.getElementById('tg-team').value)
        params.set('goal_type', document.getElementById('tg-goal-type').value)
        params.set('operator',  document.getElementById('tg-operator').value)
        params.set('threshold', document.getElementById('tg-threshold').value)
        var t2tg = document.getElementById('tg-threshold2')
        if (t2tg && t2tg.style.display !== 'none') params.set('threshold2', t2tg.value)
      }

      return params
    }

    // renders the league table for the given matchweek from the stored matchweek_tables data
    function renderLeagueTable(mw) {
      var tbody = document.getElementById('se-league-tbody')
      var rows  = matchweekTables[String(mw)]
      if (!rows || !tbody) return

      tbody.innerHTML = rows.map(function (row) {
        // creates the qulification zones based on league position
        var zoneClass = getZoneClass(row.position, nTeams, eclEligible)
        
        return (
          '<tr class="' + zoneClass + '">' +
          '<td class="tbl-cell-sm">' + row.position + '</td>' +
          '<td>' + teamBadge(row.team) + '</td>' +
          '<td class="tbl-cell-sm">' + row.mp + '</td>' +
          '<td class="tbl-cell-sm">' + row.wins + '</td>' +
          '<td class="tbl-cell-sm">' + row.draws + '</td>' +
          '<td class="tbl-cell-sm">' + row.losses + '</td>' +
          '<td class="tbl-cell-sm">' + row.gf + '</td>' +
          '<td class="tbl-cell-sm">' + row.ga + '</td>' +
          '<td class="tbl-cell-sm">' + row.gd + '</td>' +
          '<td class="tbl-cell-sm tbl-pts">' + row.points + '</td>' +
          '</tr>'
        )
      }).join('')
    }

    // renders the 10 fixtures for the given matchweek
    function renderFixtures(mw) {
      var tbody     = document.getElementById('se-fixture-tbody')
      var mwHeader  = document.getElementById('se-fixture-mw')
      var pageLabel = document.getElementById('se-page-label')
      if (!tbody) return

      var fixtures          = fixturesByMw[String(mw)] || []
      mwHeader.textContent  = mw
      pageLabel.textContent = mw

      tbody.innerHTML = fixtures.map(function (f) {
        return (
          '<tr>' +
          '<td class="fix-home">' + teamBadgeReverse(f.home_team) + '</td>' +
          '<td class="fix-score">' + f.home_goals + '</td>' +
          '<td class="fix-dash">-</td>' +
          '<td class="fix-score">' + f.away_goals + '</td>' +
          '<td class="fix-away">' + teamBadge(f.away_team) + '</td>' +
          '</tr>'
        )
      }).join('')

      // update pagination button disabled states
      prevBtn.disabled = mw <= 1
      nextBtn.disabled = mw >= 38
    }

    // updates the slider, label and league table
    function goToLeagueMatchweek(mw) {
      currentMatchweek    = mw
      mwSlider.value      = mw
      mwLabel.textContent = mw
      renderLeagueTable(mw)
    }

    // updates only the matchweek display and pagination
    function goToFixtureMatchweek(mw) {
      currentFixtureMw = mw
      renderFixtures(mw)
    }

    // re enables the search button after a run finishes, errors, or is interrupted
    function resetUi() {
      runBtn.disabled    = false
      runBtn.textContent = 'Search'
    }

    // displays an error message in the error banner
    function showError(msg) {
      errorBanner.textContent   = msg
      errorBanner.style.display = ''
    }

    // event listeners
    scenarioTypeEl.addEventListener('change', updateScenarioFields)

    seasonEl.addEventListener('change', function () {
      loadTeamsForSeason(seasonEl.value)
      if (seStandingsSec) seStandingsSec.style.display = 'none'
      loadStandings()
    })

    if (seFromMw) {
      seFromMw.addEventListener('change', loadStandings)
    }

    document.getElementById('tr-operator').addEventListener('change', function () {
      updateRangeField('tr-operator', 'tr-threshold2', 'tr-and-label')
    })

    document.getElementById('mtr-operator').addEventListener('change', function () {
      updateRangeField('mtr-operator', 'mtr-threshold2', 'mtr-and-label')
    })

    document.getElementById('tp-operator').addEventListener('change', function () {
    updateRangeField('tp-operator', 'tp-threshold2', 'tp-and-label')
    })

    document.getElementById('tg-operator').addEventListener('change', function () {
    updateRangeField('tg-operator', 'tg-threshold2', 'tg-and-label')
    })

    // slider controls both the league table and fixture display simultaneously
    mwSlider.addEventListener('input', function () {
      goToLeagueMatchweek(parseInt(this.value))
    })

    // pagination arrows also control both displays
    prevBtn.addEventListener('click', function () {
      if (currentFixtureMw > 1) goToFixtureMatchweek(currentFixtureMw - 1)
    })

    nextBtn.addEventListener('click', function () {
      if (currentFixtureMw < 38) goToFixtureMatchweek(currentFixtureMw + 1)
    })

    // form submission handler
    form.addEventListener('submit', function (e) {
      e.preventDefault()

      if (activeSource) {
        activeSource.close()
        activeSource = null
      }

      var maxSims = parseInt(maxSimsEl.value)
      if (isNaN(maxSims) || maxSims < 1 || maxSims > MAX_SIMULATIONS) {
        showError('Simulation cap must be between 1 and ' + MAX_SIMULATIONS.toLocaleString() + '.')
        return
      }

      var params = collectParams()

      // reset ui to a clean state
      errorBanner.style.display    = 'none'
      notFoundBanner.style.display = 'none'
      resultsSection.style.display = 'none'
      matchweekTables              = {}
      fixturesByMw                 = {}
      progressFill.style.width     = '0%'
      progressFill.classList.remove('indeterminate')
      progressSection.style.display = ''
      statusMsg.textContent         = 'Connecting...'
      simCounter.textContent        = ''
      runBtn.disabled               = true
      runBtn.textContent            = 'Searching...'

      // open the sse connection to the stream endpoint
      activeSource = new EventSource(streamUrl + '?' + params.toString())

      // status events during parameter loading
      activeSource.addEventListener('status', function (e) {
        var data = JSON.parse(e.data)
        statusMsg.textContent = data.message
        if (data.message.indexOf('Loading') !== -1) {
          progressFill.classList.add('indeterminate')
        }
      })

      // progress events sent periodically while searching for the condition
      activeSource.addEventListener('progress', function (e) {
        var data = JSON.parse(e.data)
        progressFill.classList.remove('indeterminate')
        progressFill.style.width = (data.attempted / data.total * 100).toFixed(1) + '%'
        statusMsg.textContent    = 'Searching...'
        simCounter.textContent   = 'Attempt ' + data.attempted.toLocaleString() + ' of ' + data.total.toLocaleString()
      })

      // complete event sent when the condition is first met
      activeSource.addEventListener('complete', function (e) {
        var data = JSON.parse(e.data)

        progressFill.classList.remove('indeterminate')
        progressFill.style.width = '100%'
        statusMsg.textContent    = 'Found'
        simCounter.textContent   = 'Condition met after ' + data.simulations_taken.toLocaleString() + (data.simulations_taken === 1 ? ' simulation' : ' simulations')

        // store matchweek tables (keys are strings due to json serialisation)
        matchweekTables = data.matchweek_tables

        // group flat fixture list by matchweek using string keys for consistency
        data.fixtures.forEach(function (f) {
          var key = String(f.matchweek)
          if (!fixturesByMw[key]) fixturesByMw[key] = []
          fixturesByMw[key].push(f)
        })

        // default view is the first matchweek
        var seasonYear = parseInt(document.getElementById('se-season').value.split('/')[0])
        eclEligible    = seasonYear >= 2021
        nTeams         = data.final_table.length
        goToLeagueMatchweek(38)
        goToFixtureMatchweek(1)
        resultsSection.style.display = ''

        activeSource.close()
        activeSource = null
        resetUi()
      })

      // not_found event sent when the simulation cap is reached without the condition being met
      activeSource.addEventListener('not_found', function (e) {
        var data = JSON.parse(e.data)
        progressFill.classList.remove('indeterminate')
        progressFill.style.width     = '100%'
        statusMsg.textContent        = 'Not found'
        simCounter.textContent       = ''
        notFoundBanner.textContent   = data.message
        notFoundBanner.style.display = ''
        activeSource.close()
        activeSource = null
        resetUi()
      })

      // scenario_error events for handled backend exceptions
      activeSource.addEventListener('scenario_error', function (e) {
        var data = JSON.parse(e.data)
        showError(data.message)
        progressSection.style.display = 'none'
        activeSource.close()
        activeSource = null
        resetUi()
      })

      // onerror fires on connection level failures such as a dropped network or server crash
      activeSource.onerror = function () {
        if (!activeSource) return
        showError('Connection lost. Please try again.')
        progressSection.style.display = 'none'
        activeSource.close()
        activeSource = null
        resetUi()
      }
    })

    // initialise relegation limit on page load
    attachRelegationLimit()

  }
})()