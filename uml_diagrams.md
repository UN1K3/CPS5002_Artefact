# UML source (paste into https://mermaid.live  or  https://www.plantuml.com/plantuml  then export SVG -> draw.io)
In draw.io: Arrange > Insert > Advanced > Mermaid (or PlantUML), or import the exported SVG.

## 1. Class diagram (Mermaid)
```mermaid
classDiagram
    class Config {
        +int width
        +int height
        +int seed
        +float wall_density
        +str nav
        +str john_mode
        +str t800_mode
        +str t1000_mode
        +bool t800_intercept
        +bool t800_energy_aware
    }
    class Environment {
        +list grid
        +list safe_cells
        +list chargers
        +int version
        +passable(p) bool
        +neighbors(p)
        +move_points(p, kind) int
        +plan_cost(p, kind) int
        +line_of_sight(a, b) bool
        +update(step)
    }
    class Pathfinding {
        <<module>>
        +astar(env, start, goal, kind, extra, blocked)
        +dist_field(env, sources, kind, uniform)
        +greedy_step(env, pos, goal, occupied)
    }
    class Agent {
        <<abstract>>
        +str name
        +tuple pos
        +float health
        +int vision
        +dict memory
        +set visible
        +step(sim)
        +perceive(sim)
        +decide(sim) state, scores
        +act(sim, state)
        +next_step(sim, goal)
        +try_move(sim, cell) bool
        +attack(sim, target, dmg, hit)
        +take_damage(amount)
    }
    class John {
        +float stamina
        +threat_info(sim)
        -_toward_safety(sim)
        -_flee_step(sim)
        -_guardian_step(sim)
    }
    class T800 {
        +float energy
        +threat_info(sim)
        -_intercept_cell(sim)
        -_nearest_charger(sim)
    }
    class T1000 {
        +int stunned
        +float ambush_timer
        +bool retreating
        -_flank_costs(sim, goal)
        -_search_goal(sim)
        -_retreat_goal(sim)
    }
    class Simulation {
        +int step_no
        +str outcome
        +list events
        +list decision_log
        +step()
        +run() dict
        +goal_field()
        +share_knowledge(agent)
        +summary() dict
        +export_logs(prefix)
    }
    class Experiments {
        <<module>>
        +run_batch()
        +summarise()
        +wilson()
    }
    Agent <|-- John
    Agent <|-- T800
    Agent <|-- T1000
    Simulation "1" *-- "1" Environment
    Simulation "1" *-- "3" Agent
    Simulation --> Config
    Agent ..> Pathfinding : uses
    Agent ..> Environment : perceives
    Experiments ..> Simulation : runs N seeds
```

## 2. System architecture / one simulation tick (Mermaid flowchart)
```mermaid
flowchart TD
    A[Start step] --> B[Environment.update: hazard spreads]
    B --> C[Shuffle agent order]
    C --> D{Next agent alive?}
    D -- yes --> E[Perceive: vision radius + line of sight]
    E --> F[Share sightings John <-> T-800]
    F --> G[Update internal state: energy, regen, stamina]
    G --> H{Stunned?}
    H -- yes --> D
    H -- no --> I[Decide: FSM or utility scores]
    I --> J[Log decision + scores]
    J --> K[Act: move / attack / rest / recharge]
    K --> D
    D -- no more agents --> L[Resolve hazards and damage]
    L --> M[Record metrics and history]
    M --> N{Termination?}
    N -- John escaped / John killed / T-1000 destroyed / timeout --> O[Outcome + summary]
    N -- no --> A
```

## 3. State diagram: John (utility-based)
```mermaid
stateDiagram-v2
    [*] --> TRAVEL
    TRAVEL --> EVADE : threat score highest
    TRAVEL --> SEEK_GUARDIAN : T-800 closer than threat
    TRAVEL --> REST : stamina low, no threat
    EVADE --> TRAVEL : threat out of sight and decayed
    EVADE --> SEEK_GUARDIAN : guardian closer than threat
    SEEK_GUARDIAN --> EVADE : John adjacent to guardian (covered)
    SEEK_GUARDIAN --> TRAVEL : threat lost
    REST --> TRAVEL : stamina recovered
    REST --> EVADE : threat appears
    TRAVEL --> [*] : reaches safe zone
    EVADE --> [*] : health = 0
```

## 4. State diagram: T-800 (utility-based)
```mermaid
stateDiagram-v2
    [*] --> ESCORT
    ESCORT --> INTERCEPT : threat level high
    ESCORT --> PURSUE : T-1000 visible, John safe
    ESCORT --> RECHARGE : energy < 40%
    INTERCEPT --> ATTACK : T-1000 adjacent
    PURSUE --> ATTACK : T-1000 adjacent
    ATTACK --> INTERCEPT : T-1000 moves away
    ATTACK --> ESCORT : T-1000 lost
    INTERCEPT --> RECHARGE : energy critical and threat < 0.7
    RECHARGE --> ESCORT : energy restored
    ATTACK --> [*] : T-1000 destroyed
```

## 5. State diagram: T-1000 (adaptive)
```mermaid
stateDiagram-v2
    [*] --> AMBUSH
    AMBUSH --> PURSUE : John seen
    AMBUSH --> SEARCH : ambush timer expired (strategy switch)
    SEARCH --> PURSUE : John seen
    PURSUE --> ATTACK : John adjacent
    PURSUE --> PURSUE : no progress, flank re-route
    PURSUE --> SEARCH : memory of John too old
    ATTACK --> PURSUE : John moves away
    PURSUE --> RETREAT : health < 40% and T-800 near
    RETREAT --> PURSUE : health > 60%
    ATTACK --> [*] : John killed
```

## 6. Sequence diagram: perception -> decision -> action -> consequence (Mermaid)
```mermaid
sequenceDiagram
    participant S as Simulation
    participant E as Environment
    participant T as T-800
    participant K as T-1000
    participant J as John
    S->>E: update(step)
    S->>K: step(sim)
    K->>E: line_of_sight(John)
    K->>K: decide() -> PURSUE
    K->>E: astar(flank costs)
    K->>K: try_move()
    S->>J: step(sim)
    J->>J: perceive T-1000, threat level
    J->>J: decide() -> EVADE / SEEK_GUARDIAN
    J->>J: act(): flee_step
    S->>T: step(sim)
    T->>T: share_knowledge(John)
    T->>T: decide() -> INTERCEPT
    T->>E: astar(T-1000 route), dist_field
    T->>T: act(): move to blocking cell
    S->>E: resolve hazard damage
    S->>S: record metrics, check termination
```

## 7. PlantUML - class diagram
```plantuml
@startuml
skinparam classAttributeIconSize 0
abstract class Agent {
  +name: str
  +pos: tuple
  +health: float
  +vision: int
  +memory: dict
  +step(sim)
  +perceive(sim)
  +{abstract} decide(sim)
  +{abstract} act(sim, state)
  +next_step(sim, goal)
  +try_move(sim, cell)
  +attack(sim, target, dmg, hit)
}
class John { +stamina: float }
class T800 { +energy: float }
class T1000 { +stunned: int\n+ambush_timer: float }
class Environment {
  +grid
  +passable(p)
  +plan_cost(p, kind)
  +line_of_sight(a, b)
  +update(step)
}
class Simulation {
  +step_no: int
  +outcome: str
  +step()
  +run()
  +summary()
}
class Config
Agent <|-- John
Agent <|-- T800
Agent <|-- T1000
Simulation *-- Environment
Simulation *-- "3" Agent
Simulation --> Config
@enduml
```

## 8. PlantUML - T-800 state diagram
```plantuml
@startuml
[*] --> ESCORT
ESCORT --> INTERCEPT : threat level high
ESCORT --> PURSUE : T-1000 visible
ESCORT --> RECHARGE : energy < 40%
INTERCEPT --> ATTACK : adjacent
PURSUE --> ATTACK : adjacent
ATTACK --> INTERCEPT : target moves away
RECHARGE --> ESCORT : energy restored
ATTACK --> [*] : T-1000 destroyed
@enduml
```

## 9. PlantUML - sequence diagram of one tick
```plantuml
@startuml
participant Simulation as S
participant Environment as E
participant "T-1000" as K
participant John as J
participant "T-800" as T
S -> E : update(step)
loop each agent (shuffled)
  S -> K : step()
  K -> E : line_of_sight
  K -> K : decide()
  K -> K : act()
end
S -> E : resolve hazards
S -> S : record metrics / check termination
@enduml
```
