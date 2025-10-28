

class Trainer():
    def __init__(
        self,

    ):
        super().__init__()



def get_model(cfg):
    return None

class DQNAgent():
    def __init__(
        self,
        cfg,
        device
    ):
        self.cfg = cfg
        self.eps = cfg.eps
        self.value_network_local = get_model(cfg).to(device)
        self.value_network_target = get_model(cfg).to(device)

        self.optimizer = optim.Adam(params=self.value_network_locall.parameters(), lr=cfg.lr)


    def step(self, states, actions, rewards, next_states, dones):


    def act(self, state):
        """
        state보고 action 선택
        """

class DQNTrainer(Trainer):
    def __init__(
        self, 
        cfg,
        agent,
        environment,

    ):
        self.cfg = cfg
        self.max_episode = cfg.max_episode
        self.max_timestep = cfg.max_timestep
        self.agent = agent
        self.environment = environment

    def train(self):
        for episode in range(1, self.max_episode+1):
            # Get Initial State
            states = self.environment.reset()
            # noise reset
            self.agent.reset()
            for t in range(self.max_timestep):



class A3CTrainer(Trainer):
    