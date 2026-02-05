import random
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass, field
from copy import deepcopy


@dataclass
class Gene:
    """A single scheduled class entry"""
    group_id: str
    timeslot_id: str
    subject_id: str
    teacher_id: str
    room_id: str


@dataclass
class Chromosome:
    """A complete schedule (collection of genes)"""
    genes: List[Gene] = field(default_factory=list)
    fitness: float = 0.0


class GeneticScheduler:
    """
    Genetic Algorithm for automatic timetable scheduling
    
    Hard Constraints (must be satisfied 100%):
    1. Total periods per subject = theory + practice
    2. Period 5 every day = lunch break (no classes)
    3. All registered subjects must be scheduled
    4. Max 10 periods per day per group
    5. Teacher can only teach 1 group at a time
    6. Room can only host 1 class at a time
    7. Teacher can only teach subjects in teach.csv
    8. Special conditions (e.g., leader meeting)
    """
    
    def __init__(
        self,
        groups: List[Dict],
        teachers: List[Dict],
        subjects: List[Dict],
        rooms: List[Dict],
        registers: List[Dict],
        teaches: List[Dict],
        timeslots: List[Dict],
        population_size: int = 100,
        generations: int = 500,
        mutation_rate: float = 0.1,
        crossover_rate: float = 0.8,
        elite_size: int = 5
    ):
        self.groups = {g["group_id"]: g for g in groups}
        self.teachers = {t["teacher_id"]: t for t in teachers}
        self.subjects = {s["subject_id"]: s for s in subjects}
        self.rooms = {r["room_id"]: r for r in rooms}
        self.registers = registers
        self.teaches = teaches
        self.timeslots = timeslots
        
        # Pre-compute useful mappings
        self.subject_teachers = self._build_subject_teachers()
        self.group_subjects = self._build_group_subjects()
        self.available_timeslots = self._get_available_timeslots()
        self.timeslot_map = {ts["timeslot_id"]: ts for ts in timeslots}
        
        # GA parameters
        self.population_size = population_size
        self.generations = generations
        self.mutation_rate = mutation_rate
        self.crossover_rate = crossover_rate
        self.elite_size = elite_size
        
        # Stats
        self.stats = {
            "generations_run": 0,
            "best_fitness": 0,
            "constraints_satisfied": False
        }
    
    def _build_subject_teachers(self) -> Dict[str, List[str]]:
        """Map subject_id to list of teachers who can teach it"""
        mapping = {}
        for t in self.teaches:
            subj = t["subject_id"]
            teacher = t["teacher_id"]
            if subj not in mapping:
                mapping[subj] = []
            mapping[subj].append(teacher)
        return mapping
    
    def _build_group_subjects(self) -> Dict[str, List[Dict]]:
        """Map group_id to list of subjects they need to take (with period counts)"""
        mapping = {}
        for reg in self.registers:
            group = reg["group_id"]
            subj_id = reg["subject_id"]
            
            if group not in mapping:
                mapping[group] = []
            
            subj = self.subjects.get(subj_id, {})
            total_periods = subj.get("theory", 0) + subj.get("practice", 0)
            
            mapping[group].append({
                "subject_id": subj_id,
                "periods": total_periods
            })
        
        return mapping
    
    def _get_available_timeslots(self) -> List[str]:
        """Get list of available timeslot IDs (excluding period 5 - lunch)"""
        available = []
        for ts in self.timeslots:
            if ts.get("period") != 5:  # Skip lunch break
                available.append(ts["timeslot_id"])
        return available
    
    def _create_requirements(self) -> List[Dict]:
        """Create list of all classes that need to be scheduled"""
        requirements = []
        
        for group_id, subjects in self.group_subjects.items():
            for subj_info in subjects:
                subj_id = subj_info["subject_id"]
                periods = subj_info["periods"]
                
                # Each period needs a separate slot
                for _ in range(periods):
                    requirements.append({
                        "group_id": group_id,
                        "subject_id": subj_id,
                        "teachers": self.subject_teachers.get(subj_id, [])
                    })
        
        return requirements
    
    def _create_initial_chromosome(self, requirements: List[Dict]) -> Chromosome:
        """Create a random initial chromosome"""
        genes = []
        room_ids = list(self.rooms.keys())
        
        for req in requirements:
            # Random teacher from available teachers for this subject
            teachers = req["teachers"]
            teacher_id = random.choice(teachers) if teachers else ""
            
            # Random timeslot
            timeslot_id = random.choice(self.available_timeslots) if self.available_timeslots else ""
            
            # Random room
            room_id = random.choice(room_ids) if room_ids else ""
            
            genes.append(Gene(
                group_id=req["group_id"],
                timeslot_id=timeslot_id,
                subject_id=req["subject_id"],
                teacher_id=teacher_id,
                room_id=room_id
            ))
        
        return Chromosome(genes=genes)
    
    def _calculate_fitness(self, chromosome: Chromosome) -> float:
        """
        Calculate fitness score based on constraint violations
        Higher score = fewer violations = better schedule
        """
        violations = 0
        max_violations = len(chromosome.genes) * 4  # Possible violations per gene
        
        # Track conflicts
        teacher_slots = {}  # (teacher_id, timeslot_id) -> count
        room_slots = {}     # (room_id, timeslot_id) -> count
        group_slots = {}    # (group_id, timeslot_id) -> count
        group_day_periods = {}  # (group_id, day) -> count
        
        for gene in chromosome.genes:
            # Constraint 5: Teacher can only teach 1 group at a time
            key = (gene.teacher_id, gene.timeslot_id)
            teacher_slots[key] = teacher_slots.get(key, 0) + 1
            if teacher_slots[key] > 1:
                violations += 10  # Heavy penalty for teacher conflict
            
            # Constraint 6: Room can only host 1 class at a time
            key = (gene.room_id, gene.timeslot_id)
            room_slots[key] = room_slots.get(key, 0) + 1
            if room_slots[key] > 1:
                violations += 10  # Heavy penalty for room conflict
            
            # Group can only be in 1 place at a time
            key = (gene.group_id, gene.timeslot_id)
            group_slots[key] = group_slots.get(key, 0) + 1
            if group_slots[key] > 1:
                violations += 15  # Very heavy penalty
            
            # Constraint 4: Max 10 periods per day
            ts = self.timeslot_map.get(gene.timeslot_id, {})
            day = ts.get("day", "")
            key = (gene.group_id, day)
            group_day_periods[key] = group_day_periods.get(key, 0) + 1
            if group_day_periods[key] > 10:
                violations += 5
            
            # Constraint 7: Teacher can only teach subjects in teach.csv
            valid_teachers = self.subject_teachers.get(gene.subject_id, [])
            if gene.teacher_id not in valid_teachers:
                violations += 20  # Very heavy penalty
            
            # Constraint 2: Period 5 is lunch break (should not happen if available_timeslots is correct)
            if ts.get("period") == 5:
                violations += 50  # Extreme penalty
        
        # Calculate fitness (inverse of violations)
        if violations == 0:
            return 1.0  # Perfect score
        else:
            return 1.0 / (1.0 + violations)
    
    def _select_parents(self, population: List[Chromosome]) -> Tuple[Chromosome, Chromosome]:
        """Tournament selection for parents"""
        tournament_size = 5
        
        def tournament():
            contestants = random.sample(population, min(tournament_size, len(population)))
            return max(contestants, key=lambda c: c.fitness)
        
        return tournament(), tournament()
    
    def _crossover(self, parent1: Chromosome, parent2: Chromosome) -> Tuple[Chromosome, Chromosome]:
        """Two-point crossover"""
        if random.random() > self.crossover_rate:
            return deepcopy(parent1), deepcopy(parent2)
        
        if len(parent1.genes) < 2:
            return deepcopy(parent1), deepcopy(parent2)
        
        # Two-point crossover
        point1 = random.randint(0, len(parent1.genes) - 1)
        point2 = random.randint(point1, len(parent1.genes))
        
        child1_genes = (
            deepcopy(parent1.genes[:point1]) +
            deepcopy(parent2.genes[point1:point2]) +
            deepcopy(parent1.genes[point2:])
        )
        
        child2_genes = (
            deepcopy(parent2.genes[:point1]) +
            deepcopy(parent1.genes[point1:point2]) +
            deepcopy(parent2.genes[point2:])
        )
        
        return Chromosome(genes=child1_genes), Chromosome(genes=child2_genes)
    
    def _mutate(self, chromosome: Chromosome) -> Chromosome:
        """Mutation: randomly change timeslot, room, or teacher for some genes"""
        room_ids = list(self.rooms.keys())
        
        for gene in chromosome.genes:
            if random.random() < self.mutation_rate:
                mutation_type = random.choice(["timeslot", "room", "teacher"])
                
                if mutation_type == "timeslot" and self.available_timeslots:
                    gene.timeslot_id = random.choice(self.available_timeslots)
                
                elif mutation_type == "room" and room_ids:
                    gene.room_id = random.choice(room_ids)
                
                elif mutation_type == "teacher":
                    valid_teachers = self.subject_teachers.get(gene.subject_id, [])
                    if valid_teachers:
                        gene.teacher_id = random.choice(valid_teachers)
        
        return chromosome
    
    def _repair(self, chromosome: Chromosome) -> Chromosome:
        """Try to repair obvious constraint violations"""
        # Fix teacher assignment for subjects
        for gene in chromosome.genes:
            valid_teachers = self.subject_teachers.get(gene.subject_id, [])
            if gene.teacher_id not in valid_teachers and valid_teachers:
                gene.teacher_id = random.choice(valid_teachers)
        
        return chromosome
    
    def run(self) -> List[Dict]:
        """Run the genetic algorithm"""
        # Create requirements
        requirements = self._create_requirements()
        
        if not requirements:
            return []
        
        # Initialize population
        population = [self._create_initial_chromosome(requirements) 
                      for _ in range(self.population_size)]
        
        # Calculate initial fitness
        for chromosome in population:
            chromosome.fitness = self._calculate_fitness(chromosome)
        
        best_chromosome = max(population, key=lambda c: c.fitness)
        self.stats["best_fitness"] = best_chromosome.fitness
        
        # Evolution loop
        for generation in range(self.generations):
            # Sort by fitness
            population.sort(key=lambda c: c.fitness, reverse=True)
            
            # Check if we found a perfect solution
            if population[0].fitness == 1.0:
                self.stats["constraints_satisfied"] = True
                self.stats["generations_run"] = generation
                best_chromosome = population[0]
                break
            
            # Elitism: keep top performers
            new_population = population[:self.elite_size]
            
            # Generate rest of population through crossover and mutation
            while len(new_population) < self.population_size:
                parent1, parent2 = self._select_parents(population)
                child1, child2 = self._crossover(parent1, parent2)
                
                child1 = self._mutate(child1)
                child2 = self._mutate(child2)
                
                child1 = self._repair(child1)
                child2 = self._repair(child2)
                
                child1.fitness = self._calculate_fitness(child1)
                child2.fitness = self._calculate_fitness(child2)
                
                new_population.extend([child1, child2])
            
            population = new_population[:self.population_size]
            
            # Update best
            current_best = max(population, key=lambda c: c.fitness)
            if current_best.fitness > best_chromosome.fitness:
                best_chromosome = current_best
                self.stats["best_fitness"] = best_chromosome.fitness
            
            self.stats["generations_run"] = generation + 1
        
        # Convert best chromosome to schedule format
        return self._chromosome_to_schedule(best_chromosome)
    
    def _chromosome_to_schedule(self, chromosome: Chromosome) -> List[Dict]:
        """Convert chromosome to output schedule format"""
        schedule = []
        for gene in chromosome.genes:
            schedule.append({
                "group_id": gene.group_id,
                "timeslot_id": gene.timeslot_id,
                "subject_id": gene.subject_id,
                "teacher_id": gene.teacher_id,
                "room_id": gene.room_id
            })
        return schedule
    
    def get_stats(self) -> Dict:
        """Get algorithm statistics"""
        return self.stats
