"""Sport codes with special handling."""

# "その他": a sport outside the fixed list. A game with it names the sport itself
# (games.sport_name); it is not offered as a profile sport.
OTHER_SPORT = "other"

# "フリースポーツ": no set sport; the players meet and decide what to play there.
# A game can have it, but it is not offered as a profile sport.
FREE_SPORT = "free"

# Sports a game can have but a profile cannot.
GAME_ONLY_SPORTS = frozenset({OTHER_SPORT, FREE_SPORT})
