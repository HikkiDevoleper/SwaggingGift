import { useState, useEffect, useRef } from 'react';
import { Gift, Award, Star, Settings } from 'lucide-react';

const EMOJIS = ['🌹', '💐', '🎂', '🧸', '❤️', '🏆', '💎', '💀'];
const ITEM_WIDTH = 80;

function WinModal({ prize, onClose }) {
  if (!prize) return null;
  const isWin = prize.type !== 'nothing';
  return (
    <div className="fixed inset-0 bg-black/80 backdrop-blur-md z-50 flex items-center justify-center animate-in fade-in duration-300">
      <div className="glass p-8 rounded-3xl w-[90%] max-w-sm text-center transform scale-100 animate-in zoom-in-95 duration-300">
        <div className="text-7xl mb-6">{isWin ? prize.emoji : '💀'}</div>
        <h2 className="text-3xl font-extrabold mb-2 text-white">
          {isWin ? `Вы выиграли ${prize.name}!` : 'Не повезло'}
        </h2>
        <p className="text-gray-300 text-sm mb-8">
          {isWin ? `Редкость: ${prize.rarity}. Подарок сохранен!` : 'Ничего страшного, попробуйте еще раз!'}
        </p>
        <button
          onClick={onClose}
          className="w-full bg-white text-black font-bold py-4 rounded-xl text-lg hover:bg-gray-200 transition"
        >
          Супер!
        </button>
      </div>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [inventory, setInventory] = useState([]);
  const [spinCost, setSpinCost] = useState(15);
  const [isOwner, setIsOwner] = useState(false);
  const [isSpinning, setIsSpinning] = useState(false);
  const [winPrize, setWinPrize] = useState(null);
  
  const trackRef = useRef(null);
  const tg = window.Telegram?.WebApp;
  
  useEffect(() => {
    if (tg) tg.expand();
    const initData = tg?.initData || "placeholder";
    
    // Create random items for the visual track
    const track = trackRef.current;
    if (track) {
      track.innerHTML = '';
      for (let i = 0; i < 50; i++) {
        const div = document.createElement('div');
        div.className = 'w-20 h-20 flex-shrink-0 flex items-center justify-center text-5xl mx-2 rounded-2xl glass border-t border-white/20';
        div.innerText = EMOJIS[Math.floor(Math.random() * EMOJIS.length)];
        track.appendChild(div);
      }
    }

    loadData(initData);
  }, []);

  const loadData = async (initData) => {
    try {
      const res = await fetch('/api/user/me', {
        headers: { 'X-Telegram-Init-Data': initData }
      });
      const data = await res.json();
      if (data.user) {
        setUser(data.user);
        setInventory(data.inventory || []);
        setSpinCost(data.spin_cost || 15);
        setIsOwner(data.is_owner || false);
      }
    } catch(e) { console.error("Load fail", e) }
  };

  const spin = async () => {
    if (isSpinning) return;
    setIsSpinning(true);
    if(tg) tg.HapticFeedback.impactOccurred('medium');

    const initData = tg?.initData || "placeholder";

    try {
      const res = await fetch('/api/spin', {
        method: 'POST',
        headers: { 'X-Telegram-Init-Data': initData }
      });
      const data = await res.json();
      
      if (!res.ok && data.invoiceLink) {
        tg.openInvoice(data.invoiceLink, async (status) => {
          if (status === 'paid') {
            setTimeout(spin, 1200); // 1.2s buffer for webhook to save
          } else {
            setIsSpinning(false);
          }
        });
        return;
      }
      
      if (!res.ok) {
        tg?.showAlert(data.error || "Ошибка");
        setIsSpinning(false);
        return;
      }

      // Animate
      const targetIndex = 40; 
      const prize = data.prize;
      
      const track = trackRef.current;
      track.style.transition = 'none';
      track.style.transform = `translateX(0px)`;
      
      // Force prize emoji into the landing slot
      track.children[targetIndex].innerText = prize.emoji;
      
      await new Promise(r => requestAnimationFrame(r));
      
      // Calculate offset to perfectly center
      // Each item is 80px + 16px (mx-2 = 8px * 2) = 96px total width per slot
      const totalItemWidth = 96;
      const containerWidth = track.parentElement.offsetWidth;
      const offset = (targetIndex * totalItemWidth) + (totalItemWidth / 2) - (containerWidth / 2);
      
      track.style.transition = 'transform 3.5s cubic-bezier(0.15, 0.85, 0.15, 1)';
      track.style.transform = `translateX(-${offset}px)`;

      // Ticks
      let ticks = 0;
      const tickInt = setInterval(() => {
        if(tg?.HapticFeedback) tg.HapticFeedback.impactOccurred('light');
        if(++ticks > 30) clearInterval(tickInt);
      }, 100);

      setTimeout(() => {
        clearInterval(tickInt);
        if(tg?.HapticFeedback) tg.HapticFeedback.notificationOccurred(prize.type !== 'nothing' ? 'success' : 'warning');
        setWinPrize(prize);
        loadData(initData); // Refresh inventory & stats
      }, 3700);

    } catch (e) {
      setIsSpinning(false);
    }
  };

  const closeWin = () => {
    setWinPrize(null);
    setIsSpinning(false);
  };

  return (
    <div className="min-h-screen pb-12">
      <WinModal prize={winPrize} onClose={closeWin} />
      
      {/* Header */}
      <header className="p-4 flex items-center justify-between sticky top-0 bg-black/50 backdrop-blur-lg z-10 border-b border-white/5">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-full bg-gradient-to-tr from-pink-500 to-orange-400 flex items-center justify-center font-bold text-xl shadow-lg border border-white/20">
            {user?.first_name?.[0] || "?"}
          </div>
          <div>
            <h1 className="font-bold text-lg leading-tight">{user?.first_name || "Игрок"}</h1>
            <p className="text-xs text-blue-400 font-medium tracking-wide relative top-[-2px]">
              Swagging Player
            </p>
          </div>
        </div>
        <div className="glass px-4 py-2 rounded-2xl flex items-center gap-2 font-bold text-lg shadow-inner">
          <span>{user?.stars_spent || 0}</span>
          <Star className="w-5 h-5 text-yellow-400 fill-yellow-400" />
        </div>
      </header>

      <main className="px-4 mt-8 flex flex-col items-center max-w-lg mx-auto">
        <div className="text-center animate-in slide-in-from-bottom-4 duration-500">
          <h2 className="text-4xl font-extrabold tracking-tight mb-2 uppercase text-transparent bg-clip-text bg-gradient-to-r from-pink-500 to-orange-400">
            Испытай удачу
          </h2>
          <p className="text-gray-400 text-sm font-medium">Крути рулетку и выигрывай настоящие подарки</p>
        </div>

        {/* Roulette UI */}
        <div className="w-full mt-10 relative">
          <div className="absolute -top-3 left-1/2 -translate-x-1/2 w-6 h-6 rotate-45 bg-pink-500 z-20 border-b-4 border-r-4 border-black box-content rounded-sm drop-shadow-[0_0_15px_rgba(255,42,95,0.8)]"></div>
          <div className="roulette-container w-full h-[120px] rounded-3xl bg-[#131317] overflow-hidden border border-white/10 relative">
            <div className="absolute top-0 bottom-0 left-1/2 w-[2px] bg-pink-500/50 -translate-x-1/2 z-10 box-shadow-[0_0_10px_#ff2a5f]"></div>
            <div ref={trackRef} className="flex h-full items-center px-4 w-max">
              {/* JS Populates Slots */}
            </div>
            
            {/* Fade overlays */}
            <div className="absolute inset-y-0 left-0 w-16 bg-gradient-to-r from-[#131317] to-transparent z-10 pointer-events-none"></div>
            <div className="absolute inset-y-0 right-0 w-16 bg-gradient-to-l from-[#131317] to-transparent z-10 pointer-events-none"></div>
          </div>
        </div>

        <button 
          onClick={spin}
          disabled={isSpinning}
          className={`glow-btn w-full py-5 rounded-2xl mt-12 text-xl font-bold tracking-wide flex items-center justify-center gap-3 transition-all ${!isSpinning && 'animate-glow hover:scale-[1.02]'}`}
        >
          {isSpinning ? 'КРУТИМ...' : `ИГРАТЬ ЗА ${spinCost}`} 
          {!isSpinning && <Star className="w-6 h-6 fill-white" />}
        </button>

        {isOwner && (
          <button onClick={() => tg?.showAlert("Перейди в бот для настроек.")} className="mt-6 flex items-center gap-2 text-gray-400 hover:text-white transition bg-white/5 px-4 py-2 rounded-xl text-sm font-medium">
            <Settings className="w-4 h-4" /> Панель разработчика
          </button>
        )}
      </main>

      <section className="px-5 mt-16 max-w-lg mx-auto">
        <div className="flex items-center gap-2 mb-6">
          <Award className="text-pink-500 w-6 h-6" />
          <h3 className="font-bold text-2xl">Твой инвентарь</h3>
        </div>
        
        <div className="flex flex-col gap-3">
          {inventory.length === 0 ? (
            <div className="glass p-8 text-center rounded-2xl text-gray-400 border-dashed">
              Пока пусто. Выиграй свой первый подарок!
            </div>
          ) : (
            inventory.map((item, i) => (
              <div key={i} className="glass p-4 rounded-2xl flex items-center justify-between hover:bg-white/10 transition group">
                <div className="flex items-center gap-4">
                  <div className="text-4xl group-hover:scale-110 transition-transform">{item.emoji}</div>
                  <div>
                    <div className="font-bold text-lg leading-tight text-white/90">{item.name}</div>
                    <div className="text-sm text-pink-400 font-medium">{item.rarity}</div>
                  </div>
                </div>
                <div className="text-xs text-gray-500 font-medium bg-black/40 px-3 py-1.5 rounded-lg">{item.date}</div>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  )
}
