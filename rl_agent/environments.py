import gym
import talib
from sklearn.preprocessing import scale



class DataSource:
    # 이건 단일 주가
    def __init__(self, trading_days=252, ticker='AAPL', normalize=True):
        self.ticker = ticker
        self.trading_days = trading_days
        self.normalize = normalize
        self.data = eslf.load_data()
        self.preprocess_data()
        self.min_values = self.data.min()
        self.max_values = self.data.max()
        self.step = 0
        self.offset = None
    def load_data(self):
        idx = pd.IndexSlice
        with pd.HDFStore('../data/assets.h5') as store:
            df = (store['quandl/wiki/prices']
                  .loc[idx[:, self.ticker],
                       ['adj_close', 'adj_volume', 'adj_low', 'adj_high']]
                  .dropna()
                  .sort_index())
        df.columns = ['close', 'volume', 'low', 'high']

        return df

    def preprocess_data(self):
        # pandas 함수로 계산할 수 있는 것들
        self.data['returns'] = self.data.close.pct_change()
        self.data['ret_2'] = self.data.close.pct_change(2)
        self.data['ret_5'] = self.data.close.pct_change(5)
        self.data['ret_10'] = self.data.close.pct_change(10)
        self.data['ret_21'] = self.data.close.pct_change(21)

        # talib 함수로 계산할 수 있는 것들 
        self.data['rsi'] = talib.STOCHRSI(self.data.close)[1]
        self.data['macd'] = talib.MACD(self.data.close)[1]
        self.data['atr'] = talib.ATR(self.data.high, self.data.low, self.data.close)

        slowk, slowd = talib.STOCH(self.data.high, self.data.low, self.data.close)
        self.data['stoch'] = slowd - slowk
        self.data['atr'] = talib.ATR(self.data.high, self.data.low, self.data.close)
        self.data['ultosc'] = talib.ULTOSC(self.data.high, self.data.low, self.data.close)

        self.data = (self.data.replace((np.inf, -np.inf), np.nan)).drop(['high', 'low', 'close', 'volume'], axis=1).dropna()
        
        r = self.data.returns.copy()
        if self.normalize:
            self.data = pd.DataFrame(
                scale(self.data),
                index=self.data.index,
                columns=self.data.columns
            )
        
        features = self.data.columns.drop('returns')
        self.data['returns'] = r  # don't scale returns
        self.data = self.data.loc[:, ['returns'] + list(features)]

    def reset(self):
        high = len(self.data.index) - self.trading_days
        self.offset = np.random.randint(low=0, high=high)
        self.step = 0

     def take_step(self):
        """Returns data for current trading day and done signal"""
        obs = self.data.iloc[self.offset + self.step].values
        self.step += 1
        done = self.step > self.trading_days
        return obs, done
        

class TradingSimulator:
    def __init__(
        self,
        steps,
        trading_cost_bps,
        time_cost_bps
    ):
        self.trading_cost_bps = trading_cost_bps
        self.time_cost_bps = time_cost_bps
        self.steps = steps

        self.step = 0
        self.actions = np.zeros(self.steps)
        self.navs = np.ones(self.steps)
        self.market_navs = np.ones(self.steps)
        self.strategy_returns = np.ones(self.steps)
        self.positions = np.zeros(self.steps)
        self.costs = np.zeros(self.steps)
        self.trades = np.zeros(self.steps)
        self.market_returns = np.zeros(self.steps)


    def take_step(self, action, market_return):
        # 히스토리에 기록하는 느낌
        start_position = self.positions[max(0, self.step - 1)]
        start_nav = self.navs[max(0, self.step - 1)]
        start_market_nav = self.market_navs[max(0, self.step - 1)]

        self.market_returns[self.step] =  market_return
        self.actions[self.step] = action

        end_position = action - 1
        n_trades = end_position - start_position

        self.positions[self.step] = end_position
        self.trades[self.step] = n_trades

        trade_costs = abs(n_trades) * self.trading_cost_bps
        time_cost = 0 if n_trades else self.time_cost_bps
        self.costs[self.step] = trade_costs + time_cost

        reward = start_position * market_return - self.costs[max(0, self.step -1)]
        self.strategy_returns[self.step] = reward

        if self.step != 0:
            self.navs[self.step] = start_nav * (1 + self.strategy_returns[self.step])
            self.market_navs[self.step] = start_market_nav * (1 + self.market_returns[self.step])


        info = {'reward': reward,
                'nav'   : self.navs[self.step],
                'costs' : self.costs[self.step]}


        self.step += 1

        return reward, info



from gym.utils import seeding

class TradingEnvironment(gym.Env):
    def __init__(
        self,
        trading_days=252,
        trading_cost_bps=1e-3,
        time_cost_bps=1e-4,
        ticker='AAPL'
    ):
        self.trading_days = trading_days
        self.trading_cost_bps = trading_cost_bps
        self.time_cost_bps = time_cost_bps
        self.ticker = ticker
        self.data_source = DataSource(trading_days=trading_days, ticker=ticker)
        self.simulator = TradingSimulator(
            steps=self.trading_days,
            trading_cost_bps=self.trading_cost_bps,
            time_cost_bps=self.time_cost_bps,
        )
        self.action_space = spaces.Discrete(3)
        self.observation_space = spaces.Box(
            self.data_source.min_values,
            self.data_source.max_values
        )
        self.reset()

    def seed(self, seed=None):
        self.np_random, seed = seeding.np_random(seed)
        return [seed]

    def step(self, action):
        """
        args : action
        return : obs, reward, done, info
        """
        assert self.action_space.contains(action), "Invalid action"
        obs, done = self.data_source.take_step()
        reward, info = self.simulator.take_step(
            aciton=action,
            market_return=obs[0]
        )

        return obs, reward, done, info

    
    def reset(self):
        self.data_source.reset()
        self.simulator.reset()
        obs, _ = self.data_source.take_step()
        return obs

    def render(self, mode='human'):
        pass



        








class DataProcessor:
    def __init__(self, trading_days=252, ticker='AAPL', normalize=True):
        self.ticker = ticker
        self.file_list = []

        for x in Path(self.path).iterdir():
            if x.is_file():
                self.file_list.append(x.name)
            
        self.file_list.sort()

        df_list = []
        for file in file_list:
            temp_df = pd.read_csv(file)
            df_list.append(temp_df)
        merged_df = pd.concat(df_list, ignore_index=True)

        self.df = merged_df

        # 날짜 오름차순 정렬
        self.df = self.df.sort_values(by='date').reset_index(drop=True)

        # 컬럼 정렬
        self.df = self.df[['date', 'open', 'high', 'low', 'close', 'volume']]

        # 기간 필터링
        self.df['date'] = self.df['date'].str.replace('-', '')
        self.df = self.df[(self.df['date'] >= date_from) & (self.df['date'] <= date_to)]
        self.df = self.df.fillna(method='ffill').reset_index(drop=True)
        
        

    def get_data(self):
        return self.df

class Env(gym.Env):
    def __init__(
        self, 
        initial_balance,
        root_path=None
    ):
        self.initial_balance = initial_balance
        self.root_path = root_path


    def preprocess(self, df):
        """
        numpy array로 일단 다 변환해야할듯
        """
    def reset(self):
        self.krw_balance = self.initial_balance
        self.portfolio_balance = float(self.krw_balance)


        self.done = False

        return self.state


    def get_state(self):
