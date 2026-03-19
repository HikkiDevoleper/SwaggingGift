const PRIZES = [
  { key: "rose",    name: "Роза",           emoji: "🌹", rarity: "Обычный",     weight: 25, cls: "common"    },
  { key: "bouquet", name: "Букет",          emoji: "💐", rarity: "Обычный",     weight: 18, cls: "common"    },
  { key: "cake",    name: "Торт",           emoji: "🎂", rarity: "Обычный",     weight: 20, cls: "common"    },
  { key: "bear",    name: "Плюшевый мишка", emoji: "🧸", rarity: "Редкий",      weight: 12, cls: "rare"      },
  { key: "heart",   name: "Сердечко",       emoji: "❤️", rarity: "Редкий",      weight: 10, cls: "rare"      },
  { key: "trophy",  name: "Трофей",         emoji: "🏆", rarity: "Эпический",   weight: 5,  cls: "epic"      },
  { key: "gem",     name: "Кристалл",       emoji: "💎", rarity: "Легендарный", weight: 2,  cls: "legendary" },
  { key: "nothing", name: "Пусто",          emoji: "💀", rarity: "—",           weight: 35, cls: "nothing"   },
];

const TOTAL_WEIGHT = PRIZES.reduce((s, p) => s + p.weight, 0);
const NICE_EMOJIS  = PRIZES.filter(p => p.key !== "nothing").map(p => p.emoji);
