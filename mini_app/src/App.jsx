import { useState, useEffect, useRef } from 'react';
import { Award, Star, Settings, ChevronRight, Zap, Trophy, History, Wallet } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { io } from 'socket.io-client';
import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

function cn(...inputs) {
  return twMerge(clsx(inputs));
}

const EMOJIS = ['🌹', '💐', '🎂', '🧸', '❤️', '🏆', '💎', '💀'];

const springConfig = { type: 'spring', stiffness: 300, damping: 24 };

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
        className="fixed inset-0 bg-black/90 backdrop-blur-xl z-[100] flex items-center justify-center p-4"
        onClick={onClose}
      >
        <motion.div 
          variants={modalVariants}
          initial="hidden"
          animate="visible"
          exit="exit"
          onClick={(e) => e.stopPropagation()}
          className="glass-panel p-8 rounded-[32px] w-full max-w-sm text-center border-t border-white/20 relative overflow-hidden"
        >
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
            {isWin ? prize.name : 'Не повезло'}
          </h2>
          
          {isWin && (
            <div className="mb-4">
              <span className={`inline-block px-4 py-1.5 rounded-full text-xs font-bold uppercase tracking-wider ${
                prize.rarity === 'Легендарный' ? 'bg-gradient-to-r from-yellow-500 to-orange-500 text-black' :
                prize.rarity === 'Эпический' ? 'bg-purple-500/20 text-purple-300 border border-purple-500/50' :
                prize.rarity === 'Редкий' ? 'bg-blue-500/20 text-blue-300 border border-blue-500/50' :
                'bg-green-500/20 text-green-300 border border-green-500/50'
              }`}>
                {prize.rarity}
              </span>
            </div>
          )}
          
          <p className="text-white/60 text-sm font-medium mb-8">
            {isWin ? 'Подарок сохранен в инвентаре!' : 'Попробуйте ещё раз!'}
          </p>
          
          <button
            onClick={onClose}
            className="w-full bg-gradient-to-r from-pink-500 to-orange-500 text-white font-extrabold py-4 rounded-2xl text-lg active:scale-95 transition-transform shadow-lg"
          >
            {isWin ? '🎉 Забрать' : 'Закрыть'}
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
  const [isFree, setIsFree] = useState(false);
  const [socket, setSocket] = useState(null);const [isSpinning, setIsSpinning] = useState(false);
  
  const [winPrize, setWinPrize] = useState(null);
  const [isLoaded, setIsLoaded] = useState(false);
  const [checkingPayment, setCheckingPayment] = useState(false);
  
  const trackRef = useRef(null);
  const paymentCheckInterval = useRef(null);
  const tg = window.Telegram?.WebApp;
  
  useEffect(() => {
    if (tg) {
      tg.expand();
      tg.ready();
      tg.headerColor = '#09090b';
      tg.backgroundColor = '#09090b';
    }
    
    const initData = tg?.initData || "";
    const newSocket = io(window.location.origin);
    
    newSocket.on('connect', () => {
      newSocket.emit('authenticate', { initData });
    });

    newSocket.on('user_update', (data) => {
      setUser(prev => ({ ...prev, ...data }));
    });

    newSocket.on('new_win', (prize) => {
      if (!isSpinning) {
        animateSpin(prize, initData);
      }
    });

    setSocket(newSocket);
    
    if (!initData) {
      setIsLoaded(true);
      return;
    }
    
    const track = trackRef.current;
    if (track) {
      track.innerHTML = '';
      for (let i = 0; i < 60; i++) {
        const div = document.createElement('div');
        div.className = 'w-[88px] h-[88px] shrink-0 flex items-center justify-center text-5xl mx-2 rounded-[24px] glass-card shadow-lg';
        div.innerText = EMOJIS[Math.floor(Math.random() * EMOJIS.length)];
        track.appendChild(div);
      }
    }

    loadData(initData).then(() => setIsLoaded(true));
    
    return () => {
      if (paymentCheckInterval.current) {
        clearInterval(paymentCheckInterval.current);
      }
    };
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
        setIsFree(data.is_free || false);
      }
    } catch(e) { 
      console.error("Load fail", e);
    }
  };

  const checkForPaidSpin = async (initData) => {
    try {
      const res = await fetch('/api/spin', {
        method: 'POST',
        headers: { 'X-Telegram-Init-Data': initData }
      });
      const data = await res.json();
      
      if (res.ok && data.prize && data.paid) {
        if (paymentCheckInterval.current) {
          clearInterval(paymentCheckInterval.current);
          paymentCheckInterval.current = null;
        }
        setCheckingPayment(false);
        await animateSpin(data.prize, initData);
        return true;
      }
      return false;
    } catch(e) {
      console.error('Check paid spin error:', e);
      return false;
    }
  };

  const animateSpin = async (prize, initData) => {
    if (isSpinning) return;
    setIsSpinning(true);
    const targetIndex = 50;
    const track = trackRef.current;
    
    track.style.transition = 'none';
    track.style.transform = `translateX(0px)`;
    track.children[targetIndex].innerText = prize.emoji;
    
    // Add a glow effect during rotation
    track.parentElement.classList.add('roulette-spinning');
    
    await new Promise(r => requestAnimationFrame(r));
    
    const totalItemWidth = 88 + 16;
    const containerWidth = track.parentElement.offsetWidth;
    const randomOffset = (Math.random() - 0.5) * 40;
    const offset = (targetIndex * totalItemWidth) + (totalItemWidth / 2) - (containerWidth / 2) + randomOffset;
    
    track.style.transition = 'transform 4.5s cubic-bezier(0.12, 0.8, 0.15, 1)';
    track.style.transform = `translateX(-${offset}px)`;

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
      track.parentElement.classList.remove('roulette-spinning');
      if(tg?.HapticFeedback) {
        tg.HapticFeedback.notificationOccurred(prize.type !== 'nothing' ? 'success' : 'warning');
      }
      setWinPrize(prize);
      loadData(initData);
      setIsSpinning(false);
    }, 4700);
  };

  const spin = async () => {
    if (isSpinning || checkingPayment) return;
    
    const initData = tg?.initData || "";
    if (!initData) {
      if (tg?.showAlert) {
        tg.showAlert('Ошибка: Mini App не инициализирован');
      }
      return;
    }

    try {
      const res = await fetch('/api/spin', {
        method: 'POST',
        headers: { 'X-Telegram-Init-Data': initData }
      });
      const data = await res.json();
      
      // Need to pay
      if (!res.ok && data.invoiceLink) {
        if (tg?.openInvoice) {
          tg.openInvoice(data.invoiceLink, async (status) => {
            if (status === 'paid') {
              setCheckingPayment(true);
              
              // Start polling for paid spin
              let attempts = 0;
              paymentCheckInterval.current = setInterval(async () => {
                attempts++;
                const found = await checkForPaidSpin(initData);
                if (found || attempts > 20) {
                  if (paymentCheckInterval.current) {
                    clearInterval(paymentCheckInterval.current);
                    paymentCheckInterval.current = null;
                  }
                  if (!found) {
                    setIsSpinning(false);
                    setCheckingPayment(false);
                    if (tg?.showAlert) {
                      tg.showAlert('Платёж обрабатывается. Попробуйте через несколько секунд.');
                    }
                  }
                }
              }, 500);
            } else {
              setIsSpinning(false);
            }
          });
        } else {
          window.open(data.invoiceLink, '_blank');
          setIsSpinning(false);
        }
        return;
      }
      
      if (!res.ok) {
        if (tg?.showAlert) {
          tg.showAlert(data.error || "Ошибка");
        }
        setIsSpinning(false);
        return;
      }

      // Free spin or already paid
      await animateSpin(data.prize, initData);

    } catch (e) {
      console.error('Spin error:', e);
      if (tg?.showAlert) {
        tg.showAlert('Ошибка при вращении. Попробуйте снова.');
      }
      setIsSpinning(false);
      setCheckingPayment(false);
    }
  };

  if (!isLoaded) {
    return (
      <div className="min-h-screen bg-black flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-pink-500 border-t-transparent rounded-full animate-spin mx-auto mb-4"></div>
          <p className="text-white/50">Загрузка...</p>
        </div>
      </div>
    );
  }

  const winRate = user?.spins > 0 ? Math.round((user.wins / user.spins) * 100) : 0;

  return (
    <div className="min-h-screen pb-20 overflow-x-hidden relative">
      <div className="absolute top-0 right-0 w-[500px] h-[500px] bg-pink-600/10 rounded-full blur-[120px] -z-10 animate-pulse pointer-events-none" />
      <div className="absolute bottom-0 left-0 w-[500px] h-[500px] bg-orange-500/10 rounded-full blur-[120px] -z-10 animate-pulse pointer-events-none" />

      {winPrize && <WinModal prize={winPrize} onClose={() => setWinPrize(null)} />}
      
      <motion.header 
        initial={{ y: -50, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        className="p-4 flex items-center justify-between sticky top-0 bg-[#09090b]/80 backdrop-blur-2xl z-40 border-b border-white/5"
      >
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-[16px] bg-gradient-to-tr from-pink-500 to-orange-400 flex items-center justify-center font-bold text-xl shadow-[0_0_20px_rgba(255,100,100,0.3)] border border-white/20">
            {user?.first_name?.[0]?.toUpperCase() || "?"}
          </div>
          <div>
            <h1 className="font-bold text-lg leading-none tracking-tight">
              {user?.first_name || "Игрок"}
            </h1>
            <p className="text-xs text-white/50 font-medium tracking-wide mt-1">
              {isFree ? '🎁 Бесплатный режим' : `💎 ${spinCost} ⭐ за спин`}
            </p>
          </div>
        </div>
        <motion.div 
          whileHover={{ scale: 1.05 }}
          className="glass-panel px-3 py-2 rounded-2xl flex items-center gap-2 text-sm"
        >
          <div className="text-right">
            <div className="text-[10px] text-white/40 uppercase tracking-wider">Спины</div>
            <div className="text-base font-bold leading-none">{user?.spins || 0}</div>
          </div>
          <div className="w-px h-8 bg-white/10 mx-1" />
          <div className="text-right">
            <div className="text-[10px] text-white/40 uppercase tracking-wider">Побед</div>
            <div className="text-base font-bold leading-none text-pink-400">{user?.wins || 0}</div>
          </div>
        </motion.div>
      </motion.header>

      <main className="px-5 mt-6 flex flex-col items-center max-w-lg mx-auto w-full">
        <motion.div variants={fadeUp} initial="hidden" animate="visible" className="text-center mb-2">
          <h2 className="text-[48px] leading-none font-black tracking-tighter mb-2 uppercase text-transparent bg-clip-text bg-gradient-to-br from-white via-white to-white/40">
            Swagging Gift
          </h2>
          <p className="text-white/50 text-sm font-medium tracking-wide">
            Крути барабан и выигрывай Telegram-подарки
          </p>
        </motion.div>

        {/* Stats Bar */}
        <motion.div 
          variants={fadeUp} 
          initial="hidden" 
          animate="visible" 
          transition={{ delay: 0.05 }}
          className="w-full glass-panel p-4 rounded-2xl mb-8 grid grid-cols-3 gap-4"
        >
          <div className="text-center">
            <div className="text-2xl font-black text-pink-400">{winRate}%</div>
            <div className="text-xs text-white/40 mt-1">Удача</div>
          </div>
          <div className="text-center border-x border-white/10">
            <div className="text-2xl font-black text-orange-400">{user?.stars_spent || 0}</div>
            <div className="text-xs text-white/40 mt-1">⭐ Потрачено</div>
          </div>
          <div className="text-center">
            <div className="text-2xl font-black text-purple-400">{inventory.length}</div>
            <div className="text-xs text-white/40 mt-1">Призов</div>
          </div>
        </motion.div>

        {/* Roulette */}
        <motion.div 
          initial={{ scale: 0.9, opacity: 0 }} 
          animate={{ scale: 1, opacity: 1 }} 
          transition={{ delay: 0.1, type: 'spring' }}
          className="w-full relative"
        >
          <div className="absolute -top-4 left-1/2 -translate-x-1/2 z-30 flex flex-col items-center drop-shadow-[0_0_15px_rgba(255,31,113,1)]">
            <div className="w-8 h-8 rotate-45 bg-gradient-to-br from-[#FF1F71] to-[#FF8A00] rounded-sm border-2 border-black" />
          </div>
          
          <div className="roulette-container w-full h-[140px] rounded-[32px] overflow-hidden relative border border-white/10">
            <div className="absolute top-0 bottom-0 left-1/2 w-[2px] bg-gradient-to-b from-transparent via-[#FF1F71] to-transparent -translate-x-1/2 z-10" />
            <div ref={trackRef} className="flex h-full items-center px-4 w-max" />
            <div className="absolute inset-y-0 left-0 w-20 bg-gradient-to-r from-black via-black/80 to-transparent z-10 pointer-events-none" />
            <div className="absolute inset-y-0 right-0 w-20 bg-gradient-to-l from-black via-black/80 to-transparent z-10 pointer-events-none" />
          </div>
        </motion.div>

        <motion.button 
          variants={fadeUp} 
          initial="hidden" 
          animate="visible" 
          transition={{ delay: 0.2 }}
          onClick={spin}
          disabled={isSpinning || checkingPayment}
          className={`w-full py-5 rounded-[24px] mt-8 text-[22px] font-black tracking-wide flex items-center justify-center gap-3 transition-all ${
            (isSpinning || checkingPayment) ? 'glow-btn-disabled' : 'glow-btn-primary animate-breathing'
          }`}
        >
          {checkingPayment ? (
            <>
              <div className="w-6 h-6 border-3 border-white/30 border-t-white rounded-full animate-spin" />
              ОБРАБОТКА...
            </>
          ) : isSpinning ? (
            'ВРАЩЕНИЕ...'
          ) : isFree ? (
            <>🎁 ИГРАТЬ БЕСПЛАТНО</>
          ) : (
            <>
              ИГРАТЬ ЗА {spinCost}
              <Star className="w-6 h-6 fill-white drop-shadow-md" />
            </>
          )}
        </motion.button>

        {isOwner && (
          <motion.button 
            variants={fadeUp}
            initial="hidden"
            animate="visible"
            transition={{ delay: 0.25 }}
            onClick={() => {
              if (tg?.showAlert) {
                tg.showAlert("Панель управления доступна в боте через /start");
              }
            }}
            className="mt-4 flex items-center gap-2 text-white/40 hover:text-white transition bg-white/5 hover:bg-white/10 px-5 py-3 rounded-2xl text-sm font-bold"
          >
            <Settings className="w-4 h-4" /> Панель разработчика
          </motion.button>
        )}
      </main>

      <section className="px-5 mt-12 max-w-lg mx-auto w-full mb-10">
        <motion.div 
          variants={fadeUp} 
          initial="hidden" 
          whileInView="visible" 
          viewport={{ once: true }} 
          className="flex items-center justify-between mb-6"
        >
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-pink-500/20 border border-pink-500/30">
              <Award className="text-pink-500 w-5 h-5" />
            </div>
            <h3 className="font-bold text-2xl tracking-tight">Инвентарь</h3>
          </div>
          {inventory.length > 0 && (
            <span className="text-sm text-white/40 font-medium">{inventory.length} призов</span>
          )}
        </motion.div>
        
        <div className="flex flex-col gap-3">
          {inventory.length === 0 ? (
            <motion.div 
              variants={fadeUp} 
              initial="hidden" 
              animate="visible" 
              className="glass-panel p-10 text-center rounded-[24px] border-dashed border-2 border-white/10"
            >
              <div className="text-5xl mb-4">🎁</div>
              <p className="text-white/40 font-medium">Пока пусто</p>
              <p className="text-white/30 text-sm mt-2">Выиграй свой первый подарок!</p>
            </motion.div>
          ) : (
            <AnimatePresence>
              {inventory.map((item, i) => (
                <motion.div 
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: i * 0.04 }}
                  key={`${item.name}-${i}`}
                  className="glass-panel p-4 rounded-[24px] flex items-center justify-between group hover:bg-white/5 transition-colors"
                >
                  <div className="flex items-center gap-4">
                    <div className="w-[60px] h-[60px] bg-gradient-to-br from-white/10 to-white/5 rounded-2xl flex items-center justify-center text-3xl border border-white/10 shadow-inner">
                      {item.emoji}
                    </div>
                    <div>
                      <div className="font-bold text-base leading-tight text-white mb-1">{item.name}</div>
                      <div className={`text-xs font-bold uppercase tracking-wider ${
                        item.rarity === 'Легендарный' ? 'text-yellow-400' :
                        item.rarity === 'Эпический' ? 'text-purple-400' :
                        item.rarity === 'Редкий' ? 'text-blue-400' :
                        'text-green-400'
                      }`}>
                        {item.rarity}
                      </div>
                      <div className="text-[10px] text-white/30 mt-0.5">{item.date}</div>
                    </div>
                  </div>
                  <ChevronRight className="w-5 h-5 text-white/20 group-hover:text-white/40 transition-colors" />
                </motion.div>
              ))}
            </AnimatePresence>
          )}
        </div>
      </section>
    </div>
  );
}
