import { useState, useEffect, useRef } from 'react';
import { Award, Star, Settings, ChevronRight } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

const EMOJIS = ['🌹', '💐', '🎂', '🧸', '❤️', '🏆', '💎', '💀'];

// Animation presets
const fadeUp = {
  hidden: { opacity: 0, y: 20 },
  visible: { opacity: 1, y: 0, transition: { type: 'spring', stiffness: 300, damping: 24 } }
};

const modalVariants = {
  hidden: { opacity: 0, scale: 0.8, y: 50 },
  visible: { 
    opacity: 1, 
    scale: 1, 
    y: 0,
    transition: { type: 'spring', damping: 25, stiffness: 300 }
  },
  exit: { opacity: 0, scale: 0.9, y: 20, transition: { duration: 0.2 } }
};

function WinModal({ prize, onClose }) {
  if (!prize) return null;
  const isWin = prize.type !== 'nothing';

  return (
    <AnimatePresence>
      <motion.div 
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        className="fixed inset-0 bg-black/80 backdrop-blur-xl z-[100] flex items-center justify-center p-4"
      >
        <motion.div 
          variants={modalVariants}
          initial="hidden"
          animate="visible"
          exit="exit"
          className="glass-panel p-8 rounded-[32px] w-full max-w-sm text-center border-t border-white/20 relative overflow-hidden"
        >
          {/* Subtle glow behind the modal content */}
          <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-48 h-48 bg-pink-500/20 rounded-full blur-[60px] -z-10" />
          
          <motion.div 
            initial={{ scale: 0, rotate: -180 }}
            animate={{ scale: 1, rotate: 0 }}
            transition={{ type: 'spring', delay: 0.1, bounce: 0.6 }}
            className="text-[100px] leading-none mb-6 drop-shadow-2xl"
          >
            {isWin ? prize.emoji : '💀'}
          </motion.div>
          
          <h2 className="text-3xl font-black mb-2 tracking-tight text-white">
            {isWin ? prize.name : 'Эх, мимо'}
          </h2>
          <p className="text-white/60 text-sm font-medium mb-8">
            {isWin ? `Редкость: ${prize.rarity}. Подарок сохранен в инвентаре!` : 'Не расстраивайся, повезет в следующий раз!'}
          </p>
          
          <button
            onClick={onClose}
            className="w-full bg-white text-black font-extrabold py-4 rounded-2xl text-lg active:scale-95 transition-transform"
          >
            {isWin ? 'Забрать' : 'Закрыть'}
          </button>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [inventory, setInventory] = useState([]);
  const [spinCost, setSpinCost] = useState(15);
  const [isOwner, setIsOwner] = useState(false);
  const [isSpinning, setIsSpinning] = useState(false);
  const [winPrize, setWinPrize] = useState(null);
  const [isLoaded, setIsLoaded] = useState(false);
  
  const trackRef = useRef(null);
  const tg = window.Telegram?.WebApp;
  
  useEffect(() => {
    if (tg) tg.expand();
    const initData = tg?.initData || "placeholder";
    
    // Create random items for the visual track
    const track = trackRef.current;
    if (track) {
      track.innerHTML = '';
      for (let i = 0; i < 60; i++) {
        const div = document.createElement('div');
        div.className = 'w-[88px] h-[88px] shrink-0 flex items-center justify-center text-5xl mx-2 rounded-[24px] glass-card shadow-lg flex-col gap-1';
        div.innerText = EMOJIS[Math.floor(Math.random() * EMOJIS.length)];
        track.appendChild(div);
      }
    }

    loadData(initData).then(() => setIsLoaded(true));
  }, []);

  const loadData = async (initData) => {
    try {
      const res = await fetch('/api/user/me', { headers: { 'X-Telegram-Init-Data': initData } });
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
    if(tg?.HapticFeedback) tg.HapticFeedback.impactOccurred('medium');

    const initData = tg?.initData || "placeholder";

    try {
      const res = await fetch('/api/spin', {
        method: 'POST',
        headers: { 'X-Telegram-Init-Data': initData }
      });
      const data = await res.json();
      
      if (!res.ok && data.invoiceLink) {
        tg.openInvoice(data.invoiceLink, async (status) => {
          if (status === 'paid') setTimeout(spin, 1200);
          else setIsSpinning(false);
        });
        return;
      }
      
      if (!res.ok) {
        tg?.showAlert(data.error || "Ошибка");
        setIsSpinning(false);
        return;
      }

      const targetIndex = 50; 
      const prize = data.prize;
      const track = trackRef.current;
      track.style.transition = 'none';
      track.style.transform = `translateX(0px)`;
      
      // Inject prize into landing slot
      track.children[targetIndex].innerText = prize.emoji;
      
      await new Promise(r => requestAnimationFrame(r));
      
      const totalItemWidth = 88 + 16; // w-[88px] + mx-2(16px)
      const containerWidth = track.parentElement.offsetWidth;
      // Introduce slice randomness to make wheel land slightly off-center for realism
      const randomOffset = (Math.random() - 0.5) * 40; 
      const offset = (targetIndex * totalItemWidth) + (totalItemWidth / 2) - (containerWidth / 2) + randomOffset;
      
      // Powerful custom cubic bezier for an authentic heavy wheel feel
      track.style.transition = 'transform 4.5s cubic-bezier(0.12, 0.8, 0.15, 1)';
      track.style.transform = `translateX(-${offset}px)`;

      // Haptic Ticks matching deceleration
      let tickCount = 0;
      let delay = 30;
      const tick = () => {
        if(tg?.HapticFeedback) tg.HapticFeedback.impactOccurred('light');
        tickCount++;
        delay += tickCount * 2.5; 
        if(tickCount < 40) setTimeout(tick, delay);
      };
      tick();

      setTimeout(() => {
        if(tg?.HapticFeedback) tg.HapticFeedback.notificationOccurred(prize.type !== 'nothing' ? 'success' : 'warning');
        setWinPrize(prize);
        loadData(initData);
      }, 4700);

    } catch (e) {
      setIsSpinning(false);
    }
  };

  if (!isLoaded) return <div className="min-h-screen bg-black" />;

  return (
    <div className="min-h-screen pb-20 overflow-x-hidden relative">
      {/* Dynamic Background Glow */}
      <div className="absolute top-0 right-0 w-[500px] h-[500px] bg-pink-600/10 rounded-full blur-[120px] -z-10 animate-pulse pointer-events-none" />
      <div className="absolute bottom-0 left-0 w-[500px] h-[500px] bg-orange-500/10 rounded-full blur-[120px] -z-10 animate-pulse pointer-events-none" />

      {winPrize && <WinModal prize={winPrize} onClose={() => { setWinPrize(null); setIsSpinning(false); }} />}
      
      <motion.header 
        initial={{ y: -50, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        className="p-4 flex items-center justify-between sticky top-0 bg-[#09090b]/60 backdrop-blur-2xl z-40 border-b border-white/5"
      >
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-[16px] bg-gradient-to-tr from-pink-500 to-orange-400 flex items-center justify-center font-bold text-xl shadow-[0_0_20px_rgba(255,100,100,0.3)] border border-white/20">
            {user?.first_name?.[0] || "?"}
          </div>
          <div>
            <h1 className="font-bold text-lg leading-none tracking-tight">
              {user?.first_name || "Игрок"}
            </h1>
            <p className="text-xs text-white/50 font-medium tracking-wide mt-1">
              Top Player
            </p>
          </div>
        </div>
        <motion.div 
          whileHover={{ scale: 1.05 }}
          className="glass-panel px-4 py-2.5 rounded-2xl flex items-center gap-2 font-bold text-lg"
        >
          <span>{user?.stars_spent || 0}</span>
          <Star className="w-5 h-5 text-yellow-400 fill-yellow-400 drop-shadow-[0_0_8px_rgba(250,204,21,0.5)]" />
        </motion.div>
      </motion.header>

      <main className="px-5 mt-8 flex flex-col items-center max-w-lg mx-auto w-full">
        <motion.div variants={fadeUp} initial="hidden" animate="visible" className="text-center">
          <h2 className="text-[42px] leading-tight font-black tracking-tighter mb-1 uppercase text-transparent bg-clip-text bg-gradient-to-br from-white via-white to-white/40">
            Swag Wheels
          </h2>
          <p className="text-white/50 text-sm font-medium tracking-wide">
            Выигрывай премиальные Telegram-подарки
          </p>
        </motion.div>

        {/* Improved Premium Roulette Container */}
        <motion.div 
          initial={{ scale: 0.9, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ delay: 0.1, type: 'spring' }}
          className="w-full mt-12 relative"
        >
          {/* Neon Pointer */}
          <div className="absolute -top-4 left-1/2 -translate-x-1/2 z-30 flex flex-col items-center drop-shadow-[0_0_15px_rgba(255,31,113,1)]">
            <div className="w-8 h-8 rotate-45 bg-gradient-to-br from-[#FF1F71] to-[#FF8A00] rounded-sm border-2 border-black" />
          </div>
          
          <div className="roulette-container w-full h-[140px] rounded-[32px] overflow-hidden relative border border-white/10">
            {/* Center target highlight line */}
            <div className="absolute top-0 bottom-0 left-1/2 w-[2px] bg-gradient-to-b from-transparent via-[#FF1F71] to-transparent -translate-x-1/2 z-10 box-shadow-[0_0_20px_#ff2a5f]" />
            
            <div ref={trackRef} className="flex h-full items-center px-4 w-max" />
            
            {/* Dark heavy gradients on sides for depth */}
            <div className="absolute inset-y-0 left-0 w-20 bg-gradient-to-r from-black via-black/80 to-transparent z-10 pointer-events-none" />
            <div className="absolute inset-y-0 right-0 w-20 bg-gradient-to-l from-black via-black/80 to-transparent z-10 pointer-events-none" />
          </div>
        </motion.div>

        <motion.button 
          variants={fadeUp} initial="hidden" animate="visible" transition={{ delay: 0.2 }}
          onClick={spin}
          disabled={isSpinning}
          className={`w-full py-5 rounded-[24px] mt-10 text-[22px] font-black tracking-wide flex items-center justify-center gap-3 transition-colors ${!isSpinning ? 'glow-btn-primary animate-breathing' : 'glow-btn-disabled'}`}
        >
          {isSpinning ? 'ВРАЩЕНИЕ...' : `ИГРАТЬ ЗА ${spinCost}`} 
          {!isSpinning && <Star className="w-7 h-7 fill-white drop-shadow-md" />}
        </motion.button>

        {isOwner && (
          <button onClick={() => tg?.showAlert("Настройки панели в боте.")} className="mt-6 flex items-center gap-2 text-white/40 hover:text-white transition bg-white/5 hover:bg-white/10 px-5 py-3 rounded-2xl text-sm font-bold">
            <Settings className="w-4 h-4" /> Разработчик
          </button>
        )}
      </main>

      <section className="px-5 mt-16 max-w-lg mx-auto w-full mb-10">
        <motion.div variants={fadeUp} initial="hidden" whileInView="visible" viewport={{ once: true }} className="flex items-center gap-3 mb-6">
          <div className="p-2.5 rounded-xl bg-pink-500/20 border border-pink-500/30">
            <Award className="text-pink-500 w-5 h-5" />
          </div>
          <h3 className="font-bold text-2xl tracking-tight">Инвентарь</h3>
        </motion.div>
        
        <div className="flex flex-col gap-3">
          {inventory.length === 0 ? (
            <motion.div variants={fadeUp} initial="hidden" animate="visible" className="glass-panel p-8 text-center rounded-[24px] text-white/40 border-dashed border-white/20 font-medium">
              Пока пусто. Выиграй свой первый подарок!
            </motion.div>
          ) : (
            <AnimatePresence>
              {inventory.map((item, i) => (
                <motion.div 
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: i * 0.05 }}
                  key={i} 
                  className="glass-panel p-4 rounded-[24px] flex items-center justify-between group"
                >
                  <div className="flex items-center gap-4">
                    <div className="w-[60px] h-[60px] bg-white/5 rounded-2xl flex items-center justify-center text-3xl border border-white/5 shadow-inner">
                      {item.emoji}
                    </div>
                    <div>
                      <div className="font-bold text-lg leading-tight text-white mb-0.5">{item.name}</div>
                      <div className="text-xs text-pink-400 font-bold uppercase tracking-wider">{item.rarity}</div>
                    </div>
                  </div>
                  <ChevronRight className="w-5 h-5 text-white/20 group-hover:text-white/60 transition-colors" />
                </motion.div>
              ))}
            </AnimatePresence>
          )}
        </div>
      </section>
    </div>
  )
}
