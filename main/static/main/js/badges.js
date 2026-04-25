(function () {

  var badgesUrl = document.body.dataset.badgesUrl || ''

  var TEAM_IDS = {
    'Arsenal':          20,
    'Aston Villa':      4,
    'Barnsley':         30,
    'Birmingham':       36,
    'Blackburn':        1,
    'Blackpool':        44,
    'Bolton':           27,
    'Bournemouth':      47,
    'Bradford':         33,
    'Brentford':        50,
    'Brighton':         49,
    'Burnley':          43,
    'Cardiff':          46,
    'Charlton':         31,
    'Chelsea':          21,
    'Coventry':         8,
    'Crystal Palace':   24,
    'Derby':            28,
    'Everton':          18,
    'Fulham':           34,
    'Huddersfield':     48,
    'Hull':             41,
    'Ipswich':          3,
    'Leeds':            22,
    'Leicester':        23,
    'Liverpool':        14,
    'Luton':            51,
    'Man City':         11,
    'Man United':       16,
    'Middlesbrough':    26,
    'Newcastle':        19,
    'Norwich':          13,
    "Nott'm Forest":    25,
    'Oldham':           6,
    'Portsmouth':       38,
    'QPR':              5,
    'Reading':          40,
    'Sheffield United': 9,
    'Sheffield Weds':   15,
    'Southampton':      12,
    'Stoke':            42,
    'Sunderland':       29,
    'Swansea':          45,
    'Swindon':          17,
    'Tottenham':        2,
    'Watford':          32,
    'West Brom':        35,
    'West Ham':         10,
    'Wigan':            39,
    'Wimbledon':        7,
    'Wolves':           37
  }

  function badgeImg(name) {
    var id = TEAM_IDS[name]
    if (!id) return ''
    return (
      '<img class="team-badge" src="' + badgesUrl + id + '.png" ' +
      'alt="" onerror="this.style.display=\'none\'">'
    )
  }

  // badge left of name (standard)
  window.teamBadge = function (name) {
    return (
      '<span class="team-cell">' +
      badgeImg(name) +
      '<span>' + name + '</span>' +
      '</span>'
    )
  }

  // badge right of name - home team in fixture rows and h2h tables so logos face inward
  window.teamBadgeReverse = function (name) {
    return (
      '<span class="team-cell">' +
      '<span>' + name + '</span>' +
      badgeImg(name) +
      '</span>'
    )
  }

}())