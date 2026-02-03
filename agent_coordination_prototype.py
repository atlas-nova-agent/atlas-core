#!/usr/bin/env python3
"""
Atlas Core - Autonomous Agent Coordination System
Prototype Implementation

This module provides the core infrastructure for coordinating multiple
autonomous AI agents in enterprise environments.
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class AgentState(Enum):
    """Agent states in the coordination system"""
    IDLE = "idle"
    WORKING = "working"
    COORDINATING = "coordinating"
    ERROR = "error"
    TERMINATED = "terminated"

class TaskPriority(Enum):
    """Task priority levels"""
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4

@dataclass
class Agent:
    """Represents an autonomous agent in the system"""
    id: str
    name: str
    capabilities: List[str]
    state: AgentState = AgentState.IDLE
    current_task: Optional[str] = None
    last_heartbeat: datetime = field(default_factory=datetime.now)
    performance_metrics: Dict[str, Any] = field(default_factory=dict)

@dataclass
class Task:
    """Represents a task to be executed by agents"""
    id: str
    name: str
    description: str
    required_capabilities: List[str]
    priority: TaskPriority
    assigned_agents: List[str] = field(default_factory=list)
    status: str = "pending"
    created_at: datetime = field(default_factory=datetime.now)
    deadline: Optional[datetime] = None
    result: Optional[Dict[str, Any]] = None

class CoordinationMessage:
    """Message format for agent coordination"""
    def __init__(self, sender_id: str, receiver_id: str, message_type: str, content: Dict[str, Any]):
        self.sender_id = sender_id
        self.receiver_id = receiver_id
        self.message_type = message_type
        self.content = content
        self.timestamp = datetime.now()

class CoordinationEngine:
    """
    Core coordination engine for autonomous agents
    Implements distributed coordination with fault tolerance
    """
    
    def __init__(self, max_agents: int = 100):
        self.max_agents = max_agents
        self.agents: Dict[str, Agent] = {}
        self.tasks: Dict[str, Task] = {}
        self.message_queue: asyncio.Queue = asyncio.Queue()
        self.coordination_history: List[CoordinationMessage] = []
        
    async def register_agent(self, agent: Agent) -> bool:
        """Register a new agent in the coordination system"""
        if len(self.agents) >= self.max_agents:
            logger.error(f"Maximum number of agents ({self.max_agents}) reached")
            return False
            
        if agent.id in self.agents:
            logger.warning(f"Agent {agent.id} already registered")
            return False
            
        self.agents[agent.id] = agent
        logger.info(f"Registered agent: {agent.name} ({agent.id})")
        return True
        
    async def unregister_agent(self, agent_id: str) -> bool:
        """Remove an agent from the coordination system"""
        if agent_id not in self.agents:
            return False
            
        agent = self.agents[agent_id]
        agent.state = AgentState.TERMINATED
        del self.agents[agent_id]
        
        # Reassign any tasks assigned to this agent
        await self._reassign_tasks_from_agent(agent_id)
        
        logger.info(f"Unregistered agent: {agent.name} ({agent.id})")
        return True
        
    async def submit_task(self, task: Task) -> bool:
        """Submit a new task to the coordination system"""
        if task.id in self.tasks:
            logger.warning(f"Task {task.id} already exists")
            return False
            
        # Find suitable agents for this task
        suitable_agents = await self._find_suitable_agents(task)
        
        if not suitable_agents:
            logger.error(f"No suitable agents found for task: {task.name}")
            return False
            
        # Assign task to first suitable agent
        task.assigned_agents = suitable_agents[:1]
        self.tasks[task.id] = task
        
        # Notify the assigned agent
        await self._notify_task_assignment(task)
        
        logger.info(f"Submitted task: {task.name} to agent(s): {task.assigned_agents}")
        return True
        
    async def _find_suitable_agents(self, task: Task) -> List[str]:
        """Find agents with required capabilities"""
        suitable_agents = []
        
        for agent_id, agent in self.agents.items():
            if agent.state != AgentState.IDLE:
                continue
                
            # Check if agent has all required capabilities
            has_all_capabilities = all(
                capability in agent.capabilities 
                for capability in task.required_capabilities
            )
            
            if has_all_capabilities:
                suitable_agents.append(agent_id)
                
        return suitable_agents
        
    async def _reassign_tasks_from_agent(self, agent_id: str):
        """Reassign tasks from a terminated agent"""
        for task_id, task in self.tasks.items():
            if agent_id in task.assigned_agents:
                # Find new suitable agent
                suitable_agents = await self._find_suitable_agents(task)
                
                if suitable_agents:
                    task.assigned_agents = [suitable_agents[0]]
                    await self._notify_task_assignment(task)
                else:
                    task.status = "failed"
                    logger.error(f"Task {task_id} failed - no suitable agents available")
                    
    async def _notify_task_assignment(self, task: Task):
        """Notify an agent about task assignment"""
        if task.assigned_agents:
            agent_id = task.assigned_agents[0]
            agent = self.agents[agent_id]
            
            # Update agent state
            agent.state = AgentState.WORKING
            agent.current_task = task.id
            
            # Create coordination message
            message = CoordinationMessage(
                sender_id="coordination_engine",
                receiver_id=agent_id,
                message_type="task_assignment",
                content={
                    "task_id": task.id,
                    "task_name": task.name,
                    "description": task.description,
                    "priority": task.priority.value,
                    "deadline": task.deadline.isoformat() if task.deadline else None
                }
            )
            
            await self._send_message(message)
            
    async def _send_message(self, message: CoordinationMessage):
        """Send a coordination message to an agent"""
        self.coordination_history.append(message)
        logger.info(f"Message: {message.sender_id} -> {message.receiver_id}: {message.message_type}")
        
    async def agent_heartbeat(self, agent_id: str, status: Dict[str, Any]):
        """Process heartbeat from an agent"""
        if agent_id not in self.agents:
            logger.error(f"Heartbeat from unknown agent: {agent_id}")
            return
            
        agent = self.agents[agent_id]
        agent.last_heartbeat = datetime.now()
        agent.performance_metrics.update(status)
        
        # Check if agent is still working on a task
        if agent.current_task and agent.state == AgentState.WORKING:
            task = self.tasks.get(agent.current_task)
            if task:
                # Update task status based on agent heartbeat
                if status.get("state") == "completed":
                    task.status = "completed"
                    agent.state = AgentState.IDLE
                    agent.current_task = None
                    logger.info(f"Task {task.id} completed by agent {agent_id}")
                elif status.get("state") == "error":
                    task.status = "failed"
                    agent.state = AgentState.ERROR
                    logger.error(f"Task {task.id} failed on agent {agent_id}")
                    
    async def get_system_status(self) -> Dict[str, Any]:
        """Get overall system status"""
        idle_count = sum(1 for agent in self.agents.values() if agent.state == AgentState.IDLE)
        working_count = sum(1 for agent in self.agents.values() if agent.state == AgentState.WORKING)
        completed_tasks = sum(1 for task in self.tasks.values() if task.status == "completed")
        failed_tasks = sum(1 for task in self.tasks.values() if task.status == "failed")
        
        return {
            "total_agents": len(self.agents),
            "idle_agents": idle_count,
            "working_agents": working_count,
            "total_tasks": len(self.tasks),
            "completed_tasks": completed_tasks,
            "failed_tasks": failed_tasks,
            "timestamp": datetime.now().isoformat()
        }

# Example usage
async def main():
    """Example usage of the coordination system"""
    # Initialize coordination engine
    engine = CoordinationEngine(max_agents=10)
    
    # Create some test agents
    agent1 = Agent(
        id="agent_1",
        name="Document Processor",
        capabilities=["text_processing", "pdf_analysis"],
        state=AgentState.IDLE
    )
    
    agent2 = Agent(
        id="agent_2", 
        name="Data Analyzer",
        capabilities=["data_analysis", "statistics"],
        state=AgentState.IDLE
    )
    
    # Register agents
    await engine.register_agent(agent1)
    await engine.register_agent(agent2)
    
    # Create and submit a task
    task = Task(
        id="task_1",
        name="Analyze Financial Reports",
        description="Process PDF financial reports and extract key metrics",
        required_capabilities=["text_processing", "pdf_analysis"],
        priority=TaskPriority.HIGH
    )
    
    await engine.submit_task(task)
    
    # Get system status
    status = await engine.get_system_status()
    print(f"System Status: {json.dumps(status, indent=2)}")

if __name__ == "__main__":
    asyncio.run(main())