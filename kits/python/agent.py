# Importing important packages
from lux.kit import obs_to_game_state, GameState
from lux.config import EnvConfig
from lux.utils import direction_to, my_turn_to_place_factory
import numpy as np
import sys

class Agent():
    def __init__(self, player: str, env_cfg: EnvConfig) -> None:
        self.player = player
        self.opp_player = "player_1" if self.player == "player_0" else "player_0"
        np.random.seed(0)
        self.env_cfg: EnvConfig = env_cfg

    def early_setup(self, step: int, obs, remainingOverageTime: int = 60):
        if step == 0:
            # Bid 0 to not waste resources bidding and declare as the default faction
            return dict(faction="AlphaStrike", bid=0)
        else:
            game_state = obs_to_game_state(step, self.env_cfg, obs)
            # Factory placement period

            # How much water and metal you have in your starting pool to give to new factories
            water_left = game_state.teams[self.player].water
            metal_left = game_state.teams[self.player].metal

            # How many factories you have left to place
            factories_to_place = game_state.teams[self.player].factories_to_place
            # Whether it is your turn to place a factory
            my_turn_to_place = my_turn_to_place_factory(game_state.teams[self.player].place_first, step)
            if factories_to_place > 0 and my_turn_to_place:
                # we will spawn our factory in a random location with 150 metal and water if it is our turn to place
                potential_spawns = np.array(list(zip(*np.where(obs["board"]["valid_spawns_mask"] == 1))))
                spawn_loc = potential_spawns[np.random.randint(0, len(potential_spawns))]
                return dict(spawn=spawn_loc, metal=150, water=150)
            return dict()

    
    # This is where all of our changes are going to be
    def act(self, step: int, obs, remainingOverageTime: int = 60):
        # Function for adding a direction to a position
        def add_direction(pos, dir):
            new_pos = pos
            if dir == 1:
                new_pos = [pos[0],pos[1]-1]
            elif dir == 2:
                new_pos = [pos[0]+1,pos[1]]
            elif dir == 3:
                new_pos = [pos[0],pos[1]+ 1]
            elif dir == 4:
                new_pos = [pos[0]-1,pos[1]]
            return new_pos
        # Returns the input direction rotated 90 degrees to the right
        def rotate_right(dir):
            if dir == 4:
                return 1
            return dir+1
        # Returns the input direction rotated 90 degrees to the left
        def rotate_left(dir):
            if dir == 1:
                return 4
            return dir-1

        actions = dict()
    
        # Get the state of the game
        game_state = obs_to_game_state(step, self.env_cfg, obs)
        # Get all of our factories
        factories = game_state.factories[self.player]

        # Get all of our units
        units = game_state.units[self.player]
        unit_positions = []
        for uid, u in units.items():
            unit_positions.append(u.pos.tolist())


        # Loop through all of the factories
        for unit_id, factory in factories.items():
                
            # If I am able to make a light robot
            if factory.pos.tolist() not in unit_positions and \
                (factory.power >= factory.build_light_power_cost(game_state) and \
                factory.cargo.metal >= factory.build_light_metal_cost(game_state)):
                # Send the action to build a light robot
                actions[unit_id] = factory.build_light()
            
            # If I am able to water lichen
            elif factory.can_water(game_state) and factory.cargo.water > 25:
                # Water the lichen
                actions[unit_id] = factory.water()


        # Get ice information
        ice_map = game_state.board.ice

        # Loop through all of our units
        for unit_id, unit in units.items(): 
            factory_positions = []
            for fid, f in factories.items():
                factory_positions.append(f.pos.tolist())

            height = 48
            width = 48

            # Determine the closest ice block to the robot
            closest_dist = 100000000
            closest_ice = [0,0]
            for x in range(width):
                for y in range(height):
                    # If there is ice at this location
                    if ice_map[x][y] == 1:
                        dist = abs(x - unit.pos[0]) + abs(y - unit.pos[0])
                        if dist < closest_dist:
                            closest_dist = dist
                            closest_ice = [x,y]

            # Determine the closest factory to the robot
            closest_dist1 = 1000000000
            for i in range(len(factory_positions)):
                dist = abs(factory_positions[i][0] - unit.pos[0]) + abs(factory_positions[i][1] - unit.pos[1])
                if dist < closest_dist1:
                    closest_dist = dist
                    closest_factory = factory_positions[i]

            # # direction (0 = center, 1 = up, 2 = right, 3 = down, 4 = left)
            # actions[unit_id] = [unit.move(1, repeat=0, n=1)]

            direction = direction_to(unit.pos, closest_ice)
            new_pos_forward = add_direction(unit.pos, direction)
            new_pos_right = add_direction(unit.pos, rotate_right(direction))
            new_pos_left = add_direction(unit.pos, rotate_left(direction))

            direction1 = direction_to(unit.pos, closest_factory)
            new_pos_forward1 = add_direction(unit.pos, direction1)


            if len(unit.action_queue) == 0 or unit.action_queue[0][0] != 5:
                if unit.cargo.ice >= 10 and unit.power > 5:
                    actions[unit_id] = [unit.move(direction1, repeat = 0, n = 1)]
                    unit_positions.append(new_pos_forward1)
                    # if unit.pos[0] == closest_factory[0] and unit.pos[1] == closest_factory[1]:
                    #     unit.transfer(0, unit.cargo.ice, unit.cargo.ice)
                # If we are ontop of the ice
                elif unit.pos[0] == closest_ice[0] and unit.pos[1] == closest_ice[1]:
                    if unit.power > unit.dig_cost(game_state) + 7:
                        actions[unit_id] = [unit.dig(repeat = 0, n = 1)]
                    else:
                        for dir in range(1,5):
                            if (not add_direction(unit.pos,dir) in unit_positions) and unit.power >= unit.move_cost(game_state,dir):
                                actions[unit_id] = [unit.move(dir, repeat = 1, n = 1)]
                                unit_positions.append(add_direction(unit.pos, dir))
                                break
                        else:
                            actions[unit_id] = [unit.recharge(unit.power+10, repeat = 0, n = 1)]
                elif unit.power < 6:
                    actions[unit_id] = [unit.recharge(unit.power+10, repeat = 0, n = 1)]
                # If we are adjacent don't go back and forth
                elif abs(unit.pos[0] - closest_ice[0]) + abs(unit.pos[1] - closest_ice[1]) == 1 and closest_ice in unit_positions:
                    pass
                # If there is anyone infront of us, move forward
                elif not new_pos_forward in unit_positions:
                    actions[unit_id] = [unit.move(direction, repeat = 0, n = 1)]
                    unit_positions.append(new_pos_forward)
                # Try moving to the right if there is nobody there
                elif not new_pos_right in unit_positions:   
                    actions[unit_id] = [unit.move(rotate_right(direction), repeat = 0, n = 1)]
                    unit_positions.append(new_pos_right)
                # Try moving to the left if there is nobody there
                elif not new_pos_left in unit_positions:
                    actions[unit_id] = [unit.move(rotate_left(direction), repeat = 0, n = 1)]
                    unit_positions.append(new_pos_left)


        return actions

    