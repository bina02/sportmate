"""Okinawa Prefecture's 41 municipalities, the values accepted for a user's home area.

A fixed list instead of free text keeps `users.home_area` comparable with
`venues.area`, which matching filters on.
"""

OKINAWA_MUNICIPALITIES: tuple[str, ...] = (
    # Cities
    "那覇市",
    "宜野湾市",
    "石垣市",
    "浦添市",
    "名護市",
    "糸満市",
    "沖縄市",
    "豊見城市",
    "うるま市",
    "宮古島市",
    "南城市",
    # Kunigami District
    "国頭村",
    "大宜味村",
    "東村",
    "今帰仁村",
    "本部町",
    "恩納村",
    "宜野座村",
    "金武町",
    "伊江村",
    # Nakagami District
    "読谷村",
    "嘉手納町",
    "北谷町",
    "北中城村",
    "中城村",
    "西原町",
    # Shimajiri District
    "与那原町",
    "南風原町",
    "渡嘉敷村",
    "座間味村",
    "粟国村",
    "渡名喜村",
    "南大東村",
    "北大東村",
    "伊平屋村",
    "伊是名村",
    "久米島町",
    "八重瀬町",
    # Miyako District
    "多良間村",
    # Yaeyama District
    "竹富町",
    "与那国町",
)


# Bounding box of Okinawa Prefecture, from Yonaguni (west) and Hateruma (south) to the
# Daito Islands (east). A pinned game location must fall inside it.
OKINAWA_LAT_RANGE = (24.0, 28.0)
OKINAWA_LNG_RANGE = (122.9, 131.4)
