"""Türkmen dilindäki tekstler (ČERNOWIK - ýerli dilde gürleýän adam gözden geçirmeli).

Ключи и {плейсхолдеры} обязаны совпадать с ru.py - это проверяет
tests/test_texts.py. Если ключа здесь нет, бот покажет русский текст.
"""

# --- Baş menýu / başlangyç ---

WELCOME = (
    "✈️ Türkmenistana awiabiletler\n\n"
    "Size laýyk awiabiletleri taparys we bahanyň\n"
    "üýtgemegine syn etmäge kömek ederis.\n\n"
    "Näme etmek isleýärsiňiz?"
)

MAIN_MENU = (
    "✈️ Türkmenistana awiabiletler\n\n"
    "Size laýyk awiabilet tapyň ýa-da bahanyň\n"
    "üýtgemegine syn etmegi sazlaň.\n\n"
    "Hereketi saýlaň:"
)

BTN_FIND_TICKET = "🔎 Bilet tapmak"
BTN_MY_SUBSCRIPTIONS = "🔔 Ýazylmalarym"
BTN_SETTINGS = "⚙️ Sazlamalar"
BTN_BACK = "⬅️ Yza"
BTN_CANCEL = "❌ Ýatyr"
BTN_MAIN_MENU = "⬅️ Baş menýu"
BTN_OTHER_CITY = "🌎 Başga şäher"

# --- Gözleg: şäherler ---

ASK_ORIGIN = "🛫 Nireden uçýarsyňyz?\n\nŞäheri saýlaň ýa-da başga şäher ýazyň."
ASK_DESTINATION = "🛬 Nirä uçýarsyňyz?\n\nŞäheri saýlaň ýa-da başga şäher ýazyň."
ASK_CITY_MANUAL = "Şäheriň ýa-da aeroportuň adyny ýazyň."
CITY_NOT_FOUND = (
    "😔 Beýle şäher tapylmady.\n\n"
    "Adyny başgaça ýa-da iňlis dilinde ýazyp görüň."
)
CITY_CHOOSE_VARIANT = "Gerekli şäheri saýlaň:"

# --- Gözleg: seneler ---

ASK_DATE_TYPE = "📅 Haçan uçýarsyňyz?\n\nWariantyny saýlaň:"
BTN_EXACT_DATE = "📅 Takyk sene"
BTN_FLEXIBLE_DATES = "🔄 Çeýe seneler"

ASK_EXACT_DEPARTURE_DATE = (
    "Uçuş senesini şu formatda ýazyň:\n\nGG.AA.ÝÝ\n\nMeselem:\n15.10.26"
)
ASK_FLEXIBLE_DEPARTURE_RANGE = (
    "Sene aralygyny şu formatda ýazyň:\n\n"
    "GG.AA.ÝÝ-GG.AA.ÝÝ\n\nMeselem:\n15.10.26-25.10.26"
)
ASK_EXACT_RETURN_DATE = (
    "Yzyna gaýdyş senesini şu formatda ýazyň:\n\nGG.AA.ÝÝ\n\nMeselem:\n25.10.26"
)
ASK_FLEXIBLE_RETURN_RANGE = (
    "Yzyna gaýdyş sene aralygyny şu formatda ýazyň:\n\n"
    "GG.AA.ÝÝ-GG.AA.ÝÝ\n\nMeselem:\n25.10.26-05.11.26"
)

DATE_PARSE_ERROR = (
    "❌ Senäni tanap bolmady.\n\n"
    "Senäni GG.AA.ÝÝ formatynda ýazyň\n\nMeselem:\n15.10.26"
)
DATE_RANGE_PARSE_ERROR = (
    "❌ Sene aralygyny tanap bolmady.\n\n"
    "Aralygy GG.AA.ÝÝ-GG.AA.ÝÝ formatynda ýazyň\n\n"
    "Meselem:\n15.10.26-25.10.26"
)
DATE_IN_PAST_ERROR = "❌ Sene geçmişde bolup bilmez. Başga sene ýazyň."
DATE_RANGE_INVALID_ORDER_ERROR = (
    "❌ Aralygyň birinji senesi ikinjisinden öň bolmaly. Gaýtadan synanyşyň."
)
RETURN_DATE_CONFLICTS_WITH_DEPARTURE = (
    "❌ Yzyna gaýdyş senesi uçuş senesinden öň bolup bilmez. Gaýtadan synanyşyň."
)

# --- Gözleg: yzyna bilet ---

ASK_ROUND_TRIP = "🔄 Yzyna gaýdyş bileti gerekmi?"
BTN_ROUND_TRIP_YES = "Hawa, gidiş-dolanyş"
BTN_ROUND_TRIP_NO = "Ýok, diňe bir tarap"

# --- Gözleg: goşmaça parametrler ---

ASK_FILTERS = (
    "⚙️ Goşmaça parametrler\n\n"
    "Zerur bolsa gözleg çäklendirmelerini saýlaň,\n"
    "ýa-da bada-bat «Gözle» düwmesine basyň."
)
BTN_DIRECT_ONLY_OFF = "🛫 Diňe göni"
BTN_DIRECT_ONLY_ON = "✅ Diňe göni"
BTN_MAX_PRICE = "💰 Iň ýokary baha"
BTN_SEARCH = "➡️ Gözle"

ASK_MAX_PRICE = "Biletiň iň ýokary bahasyny ýazyň.\n\nMeselem:\n500"
MAX_PRICE_INVALID = "❌ Položitel san ýazyň, meselem: 500"

# --- Gözleg: ýerine ýetirilişi ---

SEARCHING = "🔎 Laýyk biletler gözlenýär...\n\nNireden: {origin}\nNirä: {destination}\nSene: {date}"

SEARCH_API_ERROR = (
    "⚠️ Biletler barada maglumat alyp bolmady.\n\n"
    "Gözlegi birneme soňrak gaýtalap görüň."
)

NO_RESULTS = (
    "😔 Laýyk bilet tapylmady.\n\n"
    "Gözleg parametrlerini üýtgedip görüň."
)
BTN_CHANGE_DATES = "🔄 Seneleri üýtget"
BTN_INCREASE_BUDGET = "💰 Býudjeti artdyr"
BTN_ALLOW_TRANSFERS = "🛫 Geçişlere rugsat ber"
BTN_TRACK_DIRECTION = "🔔 Ugra syn et"

OVER_BUDGET_RESULTS = (
    "💰 Häzir býudjetiňize laýyk\n"
    "bilet ýok.\n\n"
    "Iň arzan wariant:\n{cheapest_price} {currency}\n\n"
    "Syn etmegi açyp, has arzan bilet peýda bolanda\n"
    "habar alyp bilersiňiz."
)

# --- Bilet kartoçkasy ---

FLIGHT_CARD_DEPARTURE = "uçuş {date} sagat {time}"
FLIGHT_CARD_ARRIVAL = "inişi sagat {time}"
FLIGHT_CARD_HAS_TRANSFERS = "🔁 Geçiş bilen"
FLIGHT_CARD_PRICE = "💰 {price} {currency}"

BTN_BUY_TICKET = "🎫 Bilet satyn al"
BTN_TRACK_PRICE = "🔔 Baha syn et"

# --- Ýazylmalar ---

SUBSCRIPTION_TRACKING_STARTED = "🔔 Bahana syn ederin we laýyk wariant peýda bolanda habar ibererin."
SUBSCRIPTION_CREATION_FAILED = "⚠️ Ýazylmany döredip bolmady. Birneme soňrak gaýtadan synanyşyň."
FLIGHT_NOT_FOUND = "Bilet tapylmady."

MY_SUBSCRIPTIONS_EMPTY = (
    "🔔 Entek işjeň ýazylmalaryňyz ýok\n\n"
    "«🔎 Bilet tapmak» arkaly bilet tapyp, ýaran warianta\n"
    "«🔔 Baha syn et» düwmesine basyň —\n"
    "ol şu ýerde peýda bolar."
)

BTN_EDIT = "✏️ Üýtget"
BTN_DELETE = "🗑 Poz"

BTN_EDIT_MAX_PRICE = "💰 Iň ýokary bahany üýtget"
BTN_EDIT_REMOVE_MAX_PRICE = "♾️ Baha çäklendirmesini aýyr"
ASK_NEW_MAX_PRICE = "Täze iň ýokary bahany ýazyň.\n\nMeselem:\n400"
SUBSCRIPTION_UPDATED = "✏️ Ýazylma täzelendi."

SUBSCRIPTION_DELETED = "🗑 Ýazylma pozuldy."
SUBSCRIPTION_NOT_FOUND = "Ýazylma tapylmady."

# --- Habarlar ---

NOTIFY_NEW_FLIGHT = (
    "✈️ Täze laýyk bilet tapyldy\n\n"
    "{origin} ➜ {destination}\n{date}\n\n"
    "💰 {price} {currency}"
)
NOTIFY_PRICE_DROP = (
    "📉 Baha arzanlady\n\n"
    "{origin} ➜ {destination}\n{date}\n\n"
    "Öň: {old_price} {currency}\n"
    "Indi: {new_price} {currency}"
)
NOTIFY_FLIGHT_BACK = (
    "🔔 Bilet ýene elýeterli\n\n"
    "{origin} ➜ {destination}\n{date}\n\n"
    "💰 {price} {currency}"
)

# --- Sazlamalar ---

SETTINGS_MENU = "⚙️ Sazlamalar"
BTN_LANGUAGE = "🌐 Dil"
BTN_CURRENCY = "💱 Walýuta [{currency}]"
CHOOSE_LANGUAGE = "Interfeýs dilini saýlaň:"
CHOOSE_CURRENCY = "Bahalary görkezmek üçin walýutany saýlaň:"
LANGUAGE_UPDATED = "Dil täzelendi"
CURRENCY_UPDATED = "Walýuta täzelendi"
NOTIFICATIONS_STATUS = "🔔 Habarlar: {status}"
NOTIFICATIONS_ENABLED = "açyk"
NOTIFICATIONS_DISABLED = "ýapyk"

# --- Umumy ---

SEARCH_CANCELLED = "Gözleg ýatyryldy."

RESULTS_EXPIRED = "Gözleg netijeleri köneldi. Gözlegi täzeden başlaň."

GENERIC_ERROR = "⚠️ Bir zat ýalňyş boldy. Menýuna dolanmak üçin /start basyň."

# --- Birinji başlangyçda dil saýlamak (iki dilde birden görkezilýär) ---

CHOOSE_LANGUAGE_FIRST = "Выберите язык / Dil saýlaň:"

# --- Aýlaryň atlary (kartoçkalar üçin: «21 sentýabr») ---

MONTH_NAMES = {
    1: "ýanwar", 2: "fewral", 3: "mart", 4: "aprel", 5: "maý", 6: "iýun",
    7: "iýul", 8: "awgust", 9: "sentýabr", 10: "oktýabr", 11: "noýabr", 12: "dekabr",
}

# --- Ýazylma kartoçkasy we beýlekiler ---

AIRLINE_UNKNOWN = "Awiakompaniýa anyklanýar"
SUB_FLEXIBLE_DATES = "çeýe seneler"
SUB_PRICE_FROM = "{price} {currency}-dan"
SUB_PRICE_NOT_FOUND = "baha entek tapylmady"
SUB_BUDGET_UP_TO = "Býudjet: {price} {currency} çenli"
SUB_BUDGET_UNLIMITED = "Býudjet: çäklendirilmedik"
SUB_DIRECT_ONLY = "Diňe göni uçuşlar"
SUB_DIRECT_AND_TRANSFERS = "Göni we geçişli uçuşlar"
SUB_STATUS_ACTIVE = "🟢 Işjeň"
SUB_STATUS_PAUSED = "⏸ Togtadylan"
