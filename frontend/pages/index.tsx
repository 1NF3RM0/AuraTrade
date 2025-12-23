
import { useEffect, useRef, useState } from 'react';
import { createChart, IChartApi, ISeriesApi, CandlestickData, UTCTimestamp } from 'lightweight-charts';
import '../styles/globals.css';

// --- Helper Types ---
interface PerformanceData {
    pnl: number;
    winRate: number;
    iterations: number;
    trades: number;
}

interface WebSocketData {
    candle: CandlestickData<UTCTimestamp>;
    action: number; // 0: Hold, 1: Buy, 2: Sell
    confidence: number;
}

// --- React Component ---
const TradingDashboard = () => {
    const chartContainerRef = useRef<HTMLDivElement>(null);
    const chartRef = useRef<IChartApi | null>(null);
    const candleSeriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);

    const [isBotRunning, setIsBotRunning] = useState(false);
    const [performance, setPerformance] = useState<PerformanceData>({
        pnl: 0,
        winRate: 0,
        iterations: 0,
        trades: 0,
    });

    // --- Chart Initialization ---
    useEffect(() => {
        if (chartContainerRef.current && !chartRef.current) {
            const chart = createChart(chartContainerRef.current, {
                layout: {
                    background: { color: '#1a1a1a' },
                    textColor: '#e1e1e1',
                },
                grid: {
                    vertLines: { color: '#333' },
                    horzLines: { color: '#333' },
                },
                timeScale: {
                    timeVisible: true,
                    secondsVisible: false,
                },
            });
            chartRef.current = chart;
            candleSeriesRef.current = chart.addCandlestickSeries({
                upColor: '#26a69a', downColor: '#ef5350', borderVisible: false,
                wickUpColor: '#26a69a', wickDownColor: '#ef5350',
            });
        }

        // Resize chart on window resize
        const handleResize = () => chartRef.current?.resize(
            chartContainerRef.current?.clientWidth || 0,
            chartContainerRef.current?.clientHeight || 600
        );
        window.addEventListener('resize', handleResize);

        return () => {
            window.removeEventListener('resize', handleResize);
            chartRef.current?.remove();
        };
    }, []);

    // --- WebSocket Connection ---
    useEffect(() => {
        const ws = new WebSocket('ws://localhost:8000/ws/stream');

        ws.onopen = () => console.log('WebSocket connected');
        ws.onclose = () => console.log('WebSocket disconnected');
        ws.onerror = (error) => console.error('WebSocket Error:', error);

        ws.onmessage = (event) => {
            try {
                const data: WebSocketData = JSON.parse(event.data);
                
                // Update chart
                if (candleSeriesRef.current && data.candle) {
                    candleSeriesRef.current.update(data.candle);
                }

                // Add trade markers
                if (data.action === 1) { // Buy
                    candleSeriesRef.current?.createMarker({
                        time: data.candle.time,
                        position: 'belowBar',
                        color: '#26a69a',
                        shape: 'arrowUp',
                        text: `Buy @ ${data.candle.close.toFixed(2)}`,
                    });
                    setPerformance(prev => ({ ...prev, trades: prev.trades + 1 }));
                } else if (data.action === 2) { // Sell
                    candleSeriesRef.current?.createMarker({
                        time: data.candle.time,
                        position: 'aboveBar',
                        color: '#ef5350',
                        shape: 'arrowDown',
                        text: `Sell @ ${data.candle.close.toFixed(2)}`,
                    });
                    setPerformance(prev => ({ ...prev, trades: prev.trades + 1 }));
                }

            } catch (error) {
                console.error('Error processing WebSocket message:', error);
            }
        };

        // Cleanup on component unmount
        return () => {
            ws.close();
        };
    }, []);
    
    // --- API Interaction ---
    const handleStartBot = async () => {
        await fetch('http://localhost:8000/start_bot', { method: 'POST' });
        setIsBotRunning(true);
    };

    const handleStopBot = async () => {
        await fetch('http://localhost:8000/stop_bot', { method: 'POST' });
        setIsBotRunning(false);
    };
    
    // Fetch initial status
    useEffect(() => {
        fetch('http://localhost:8000/status')
            .then(res => res.json())
            .then(data => setIsBotRunning(data.is_running));
    }, []);


    return (
        <div className="container">
            <header className="header">
                <h1 className="title">Vanguard-Flow</h1>
                <div className="status-indicator">
                    <div className={`status-light ${isBotRunning ? 'running' : ''}`}></div>
                    <span>{isBotRunning ? 'Bot Running' : 'Bot Stopped'}</span>
                </div>
            </header>

            <main className="main-content">
                <div className="chart-container" ref={chartContainerRef} />
                <aside className="sidebar">
                    <div className="card">
                        <h2 className="card-title">Controls</h2>
                        <div className="controls">
                            <button className="start" onClick={handleStartBot} disabled={isBotRunning}>
                                Start Bot
                            </button>
                            <button className="stop" onClick={handleStopBot} disabled={!isBotRunning}>
                                Stop Bot
                            </button>
                        </div>
                    </div>
                    <div className="card">
                        <h2 className="card-title">Performance</h2>
                        <div className="card-item">
                            <span>Total PnL</span>
                            <span>${performance.pnl.toFixed(2)}</span>
                        </div>
                        <div className="card-item">
                            <span>Win Rate</span>
                            <span>{performance.winRate.toFixed(1)}%</span>
                        </div>
                        <div className="card-item">
                            <span>Total Trades</span>
                            <span>{performance.trades}</span>
                        </div>
                        <div className="card-item">
                            <span>Learning Iterations</span>
                            <span>{performance.iterations}</span>
                        </div>
                    </div>
                </aside>
            </main>
        </div>
    );
};

export default TradingDashboard;
