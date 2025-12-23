
import { useState, useEffect } from 'react';
import { ToastContainer, toast } from 'react-toastify';
import 'react-toastify/dist/ReactToastify.css';
import '../styles/globals.css'; // Assuming a global stylesheet

// --- Component ---
const SettingsPage = () => {
    const [settings, setSettings] = useState({
        mt5_login: '',
        mt5_server: '',
        deriv_token: '',
        risk_percent: 2.0,
        max_daily_loss: 5.0,
        strategy_mode: 'SAFE',
    });
    const [isLoading, setIsLoading] = useState(true);

    // Fetch current settings on component mount
    useEffect(() => {
        const fetchSettings = async () => {
            try {
                const response = await fetch('/settings');
                const data = await response.json();
                // Don't update sensitive fields if they are masked
                setSettings(prev => ({
                    ...prev,
                    mt5_server: data.mt5_server || '',
                    risk_percent: data.risk_percent || 2.0,
                    max_daily_loss: data.max_daily_loss || 5.0,
                    strategy_mode: data.strategy_mode || 'SAFE',
                }));
            } catch (error) {
                console.error("Failed to fetch settings:", error);
                toast.error("Could not load settings.");
            } finally {
                setIsLoading(false);
            }
        };
        fetchSettings();
    }, []);

    const handleInputChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
        const { name, value } = e.target;
        setSettings(prev => ({ ...prev, [name]: value }));
    };

    const handleSave = async (e: React.FormEvent) => {
        e.preventDefault();
        
        // Filter out unchanged sensitive fields
        const payload: any = { ...settings };
        if (payload.mt5_login === '') delete payload.mt5_login;
        if (payload.deriv_token === '') delete payload.deriv_token;

        try {
            const response = await fetch('/settings', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload),
            });

            if (!response.ok) {
                throw new Error('Failed to save settings.');
            }

            await response.json();
            toast.success('Configuration Updated!');
            // Clear sensitive fields after saving
            setSettings(prev => ({ ...prev, mt5_login: '', deriv_token: '' }));

        } catch (error) {
            console.error("Save error:", error);
            toast.error(String(error));
        }
    };

    if (isLoading) {
        return <div className="container">Loading settings...</div>;
    }

    return (
        <>
            <ToastContainer theme="dark" position="bottom-right" />
            <div className="container" style={{ maxWidth: '800px', margin: '2rem auto' }}>
                <h1 className="title">Bot Configuration</h1>
                <form onSubmit={handleSave} className="card" style={{ marginTop: '2rem' }}>
                    <h2 className="card-title">Broker Settings</h2>
                    
                    <div className="form-group">
                        <label>MT5 Login</label>
                        <input
                            type="password"
                            name="mt5_login"
                            value={settings.mt5_login}
                            onChange={handleInputChange}
                            placeholder="Enter new login to update"
                        />
                    </div>
                    <div className="form-group">
                        <label>MT5 Server</label>
                        <input
                            type="text"
                            name="mt5_server"
                            value={settings.mt5_server}
                            onChange={handleInputChange}
                        />
                    </div>
                    <div className="form-group">
                        <label>Deriv Token</label>
                        <input
                            type="password"
                            name="deriv_token"
                            value={settings.deriv_token}
                            onChange={handleInputChange}
                            placeholder="Enter new token to update"
                        />
                    </div>

                    <h2 className="card-title" style={{ marginTop: '2rem' }}>Risk Management</h2>
                    <div className="form-group">
                        <label>Risk Percent per Trade (%)</label>
                        <input
                            type="number"
                            name="risk_percent"
                            value={settings.risk_percent}
                            onChange={handleInputChange}
                            step="0.1"
                        />
                    </div>
                    <div className="form-group">
                        <label>Max Daily Loss (%)</label>
                        <input
                            type="number"
                            name="max_daily_loss"
                            value={settings.max_daily_loss}
                            onChange={handleInputChange}
                            step="0.1"
                        />
                    </div>

                    <h2 className="card-title" style={{ marginTop: '2rem' }}>Strategy</h2>
                     <div className="form-group">
                        <label>Strategy Mode</label>
                        <select name="strategy_mode" value={settings.strategy_mode} onChange={handleInputChange}>
                            <option value="SAFE">Safe</option>
                            <option value="AGGRESSIVE">Aggressive</option>
                        </select>
                    </div>

                    <button type="submit" className="controls button start" style={{ marginTop: '2rem', width: '100%' }}>
                        Save Settings
                    </button>
                </form>
            </div>
            <style jsx>{`
                .form-group {
                    margin-bottom: 1.5rem;
                }
                .form-group label {
                    display: block;
                    margin-bottom: 0.5rem;
                    font-weight: 600;
                }
                .form-group input, .form-group select {
                    width: 100%;
                    padding: 0.75rem;
                    background-color: #333;
                    border: 1px solid #444;
                    border-radius: 5px;
                    color: #e1e1e1;
                    font-size: 1rem;
                }
            `}</style>
        </>
    );
};

export default SettingsPage;
