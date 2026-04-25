(function () {

  var container = document.getElementById('ms-container')
  if (!container) return

  var streamUrl   = container.dataset.streamUrl
  var fixturesUrl = container.dataset.fixturesUrl
  var MAX_SIMS    = parseInt(container.dataset.maxSimulations)

  var form         = document.getElementById('ms-form')
  var seasonSelect = document.getElementById('ms-season')
  var mwLabel      = document.getElementById('ms-mw-label')
  var mwPrev       = document.getElementById('ms-mw-prev')
  var mwNext       = document.getElementById('ms-mw-next')
  var fixtureList  = document.getElementById('ms-fixture-list')
  var nSimsInput   = document.getElementById('ms-n-simulations')
  var runBtn       = document.getElementById('ms-run-btn')
  var errorBanner  = document.getElementById('ms-error-banner')
  var progressSec  = document.getElementById('ms-progress-section')
  var statusMsg    = document.getElementById('ms-status-msg')
  var simCounter   = document.getElementById('ms-sim-counter')
  var progressFill = document.getElementById('ms-progress-fill')
  var resultsSec   = document.getElementById('ms-results-section')

  var fixturesByMw  = {}
  var sortedWeeks   = []
  var currentMw     = 1
  var selectedFixture = null  // {home_team, away_team, matchweek}
  var activeSource  = null

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
  }

  function showError(msg) {
    errorBanner.textContent   = msg
    errorBanner.style.display = ''
  }

  function resetUi() {
    runBtn.disabled    = false
    runBtn.textContent = 'Run Simulation'
  }

  function loadFixtures(season) {
    fixtureList.innerHTML = '<p class="ms-msg">Loading fixtures...</p>'

    fetch(fixturesUrl + '?season=' + encodeURIComponent(season))
      .then(function (res) { return res.json() })
      .then(function (data) {
        fixturesByMw = data.fixtures
        sortedWeeks  = Object.keys(fixturesByMw).map(Number).sort(function (a, b) { return a - b })

        if (sortedWeeks.length === 0) {
          fixtureList.innerHTML = '<p class="ms-msg">No fixtures found.</p>'
          return
        }

        currentMw = sortedWeeks[0]
        renderMatchweek()
      })
      .catch(function () {
        fixtureList.innerHTML = '<p class="ms-msg">Failed to load fixtures.</p>'
      })
  }

  function renderMatchweek() {
    var idx = sortedWeeks.indexOf(currentMw)

    mwLabel.textContent = 'Matchweek ' + currentMw
    mwPrev.disabled     = idx <= 0
    mwNext.disabled     = idx >= sortedWeeks.length - 1

    var fixtures = fixturesByMw[String(currentMw)] || []

    if (fixtures.length === 0) {
      fixtureList.innerHTML = '<p class="ms-msg">No fixtures for this matchweek.</p>'
      return
    }

    fixtureList.innerHTML = fixtures.map(function (f) {
      // preserve selection when navigating back to a previously viewed matchweek
      var isSelected = (
        selectedFixture !== null &&
        selectedFixture.home_team === f.home_team &&
        selectedFixture.away_team === f.away_team &&
        selectedFixture.matchweek === currentMw
      )
      return (
        '<div class="ms-fixture-item' + (isSelected ? ' selected' : '') + '" ' +
        'data-home="' + escapeHtml(f.home_team) + '" ' +
        'data-away="' + escapeHtml(f.away_team) + '" ' +
        'data-date="' + (f.match_date || '') + '">' +
        '<span class="ms-fix-home">' + teamBadgeReverse(f.home_team) + '</span>' +
        '<span class="ms-fix-vs">vs</span>' +
        '<span class="ms-fix-away">' + teamBadge(f.away_team) + '</span>' +
        '</div>'
      )
    }).join('')

    fixtureList.querySelectorAll('.ms-fixture-item').forEach(function (el) {
      el.addEventListener('click', function () {
        selectedFixture = {
          home_team:  el.dataset.home,
          away_team:  el.dataset.away,
          matchweek:  currentMw,
          match_date: el.dataset.date,
        }
        fixtureList.querySelectorAll('.ms-fixture-item').forEach(function (item) {
          item.classList.remove('selected')
        })
        el.classList.add('selected')
        runBtn.disabled    = false
        runBtn.textContent = 'Run Simulation'
      })
    })
  }

  mwPrev.addEventListener('click', function () {
    var idx = sortedWeeks.indexOf(currentMw)
    if (idx > 0) {
      currentMw = sortedWeeks[idx - 1]
      renderMatchweek()
    }
  })

  mwNext.addEventListener('click', function () {
    var idx = sortedWeeks.indexOf(currentMw)
    if (idx < sortedWeeks.length - 1) {
      currentMw = sortedWeeks[idx + 1]
      renderMatchweek()
    }
  })

  seasonSelect.addEventListener('change', function () {
    // clear selection on season change since fixtures are different
    selectedFixture        = null
    runBtn.disabled        = true
    runBtn.textContent     = 'Select a Fixture'
    resultsSec.style.display  = 'none'
    errorBanner.style.display = 'none'
    loadFixtures(seasonSelect.value)
  })

  // renders the score probability heat map
  function renderScoreMatrix(goalMatrixPct) {
    var maxPct = 0
    for (var h = 0; h <= 10; h++) {
      for (var a = 0; a <= 10; a++) {
        if (goalMatrixPct[h][a] > maxPct) maxPct = goalMatrixPct[h][a]
      }
    }

    var header = '<thead><tr><th>H \\ A</th>'
    for (var a = 0; a <= 10; a++) header += '<th>' + a + '</th>'
    header += '</tr></thead>'

    var body = '<tbody>'
    for (var h = 0; h <= 10; h++) {
      body += '<tr><th>' + h + '</th>'
      for (var a = 0; a <= 10; a++) {
        var pct = goalMatrixPct[h][a]
        if (pct === 0) {
          body += '<td><span class="ms-matrix-cell-zero">-</span></td>'
        } else {
          var intensity = maxPct > 0 ? pct / maxPct : 0
          var alpha     = (intensity * 0.75).toFixed(3)
          var bg        = 'rgba(34, 197, 94, ' + alpha + ')'
          body += (
            '<td><span class="ms-matrix-cell" style="background:' + bg + '">' +
            pct.toFixed(2) + '%' +
            '</span></td>'
          )
        }
      }
      body += '</tr>'
    }
    body += '</tbody>'

    document.getElementById('ms-score-matrix').innerHTML = header + body
  }


  function renderH2H(h2h, ht, at) {
    var section = document.getElementById('ms-h2h-section')
    if (!h2h) {
      section.style.display = 'none'
      return
    }

    document.getElementById('ms-h2h-total').textContent    = h2h.total_matches + ' matches played'

    var total     = h2h.total_matches
    var homePct   = total > 0 ? (h2h.home_wins / total * 100).toFixed(1) : 0
    var drawPct   = total > 0 ? (h2h.draws      / total * 100).toFixed(1) : 0
    var awayPct   = total > 0 ? (h2h.away_wins  / total * 100).toFixed(1) : 0

    document.getElementById('ms-h2h-bar-home').style.width = homePct + '%'
    document.getElementById('ms-h2h-bar-draw').style.width = drawPct + '%'
    document.getElementById('ms-h2h-bar-away').style.width = awayPct + '%'

    document.getElementById('ms-h2h-label-home').textContent = ht    + ' ' + homePct + '%'
    document.getElementById('ms-h2h-label-draw').textContent = 'Draw ' + drawPct + '%'
    document.getElementById('ms-h2h-label-away').textContent = awayPct + '% ' + at

    document.getElementById('ms-h2h-hw').textContent       = h2h.home_wins
    document.getElementById('ms-h2h-draws').textContent    = h2h.draws
    document.getElementById('ms-h2h-aw').textContent       = h2h.away_wins
    document.getElementById('ms-h2h-hg').textContent       = h2h.home_avg_goals
    document.getElementById('ms-h2h-ag').textContent       = h2h.away_avg_goals
    document.getElementById('ms-h2h-hcs').textContent      = h2h.home_cs_pct + '%'
    document.getElementById('ms-h2h-acs').textContent      = h2h.away_cs_pct + '%'

    document.getElementById('ms-h2h-hw-label').textContent  = ht + ' Wins'
    document.getElementById('ms-h2h-aw-label').textContent  = at + ' Wins'
    document.getElementById('ms-h2h-hg-label').textContent  = ht + ' Avg Goals'
    document.getElementById('ms-h2h-ag-label').textContent  = at + ' Avg Goals'
    document.getElementById('ms-h2h-hcs-label').textContent = ht + ' Clean Sheets'
    document.getElementById('ms-h2h-acs-label').textContent = at + ' Clean Sheets'

    var rows = h2h.last_5.map(function (m) {
      return (
        '<tr>' +
        '<td class="ms-h2h-date">'  + escapeHtml(m.match_date)        + '</td>' +
        '<td class="ms-h2h-home">'  + teamBadgeReverse(m.home_team)   + '</td>' +
        '<td class="ms-h2h-score">' + m.home_goals + ' - ' + m.away_goals + '</td>' +
        '<td class="ms-h2h-away">'  + teamBadge(m.away_team)          + '</td>' +
        '</tr>'
      )
    }).join('')

    document.getElementById('ms-h2h-results-body').innerHTML = rows
    section.style.display = ''
  }


  function renderResults(data) {
    var ht = data.home_team
    var at = data.away_team

    document.getElementById('ms-result-title').textContent = ht + ' vs ' + at

    // outcome bar segment widths are the win/draw/loss percentages
    document.getElementById('ms-bar-home').style.width = data.home_win_pct + '%'
    document.getElementById('ms-bar-draw').style.width = data.draw_pct     + '%'
    document.getElementById('ms-bar-away').style.width = data.away_win_pct + '%'

    document.getElementById('ms-label-home').textContent = ht   + ' ' + data.home_win_pct + '%'
    document.getElementById('ms-label-draw').textContent = 'Draw ' + data.draw_pct + '%'
    document.getElementById('ms-label-away').textContent = data.away_win_pct + '% ' + at

    document.getElementById('ms-stat-hw').textContent = data.home_wins.toLocaleString() + ' (' + data.home_win_pct + '%)'
    document.getElementById('ms-stat-d').textContent  = data.draws.toLocaleString()     + ' (' + data.draw_pct     + '%)'
    document.getElementById('ms-stat-aw').textContent = data.away_wins.toLocaleString() + ' (' + data.away_win_pct + '%)'

    document.getElementById('ms-label-hg').textContent  = ht + ' Avg Goals'
    document.getElementById('ms-label-ag').textContent  = at + ' Avg Goals'
    document.getElementById('ms-label-hcs').textContent = ht + ' Clean Sheet'
    document.getElementById('ms-label-acs').textContent = at + ' Clean Sheet'

    document.getElementById('ms-stat-hg').textContent  = data.avg_home_goals
    document.getElementById('ms-stat-ag').textContent  = data.avg_away_goals
    document.getElementById('ms-stat-hcs').textContent = data.home_clean_sheet_pct + '%'
    document.getElementById('ms-stat-acs').textContent = data.away_clean_sheet_pct + '%'

    document.getElementById('ms-stat-hw').closest('.ms-stat-block').querySelector('.ms-stat-label').textContent = ht + ' Wins'
    document.getElementById('ms-stat-aw').closest('.ms-stat-block').querySelector('.ms-stat-label').textContent = at + ' Wins'

    renderScoreMatrix(data.goal_matrix_pct)

    renderH2H(data.h2h, ht, at)

    resultsSec.style.display = ''
  }

  form.addEventListener('submit', function (e) {
    e.preventDefault()

    if (!selectedFixture) {
      showError('Please select a fixture first.')
      return
    }

    if (activeSource) {
      activeSource.close()
      activeSource = null
    }

    var n = parseInt(nSimsInput.value)
    if (isNaN(n) || n < 1 || n > MAX_SIMS) {
      showError('Simulations must be between 1 and ' + MAX_SIMS.toLocaleString() + '.')
      return
    }

    var params = new URLSearchParams()
    params.set('season',        seasonSelect.value)
    params.set('home_team',     selectedFixture.home_team)
    params.set('away_team',     selectedFixture.away_team)
    params.set('matchweek',     selectedFixture.matchweek)
    params.set('n_simulations', n)
    params.set('match_date', selectedFixture.match_date || '')

    errorBanner.style.display  = 'none'
    resultsSec.style.display   = 'none'
    progressFill.classList.add('indeterminate')
    progressSec.style.display  = ''
    statusMsg.textContent      = 'Running...'
    simCounter.textContent     = ''
    runBtn.disabled            = true
    runBtn.textContent         = 'Simulating...'

    activeSource = new EventSource(streamUrl + '?' + params.toString())

    activeSource.addEventListener('status', function (e) {
      var data = JSON.parse(e.data)
      statusMsg.textContent = data.message
    })

    activeSource.addEventListener('complete', function (e) {
      var data = JSON.parse(e.data)

      progressFill.classList.remove('indeterminate')
      progressFill.style.width = '100%'
      statusMsg.textContent    = 'Complete'
      simCounter.textContent   = data.n_simulations.toLocaleString() + ' simulations'

      renderResults(data)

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

  loadFixtures(seasonSelect.value)

}())