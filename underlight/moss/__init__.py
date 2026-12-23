def nodes() -> list:
    from .accel import node
    from .steps import Steps

    return [
        Steps,
        node.MOSSImageAccelerate, node.MOSSRestartedAB2Sampler, node.MOSSPinnedTCFGScheduler, node.MOSSTailDenseScheduler,
        node.MOSSRowW8A16CLIPLoader, node.MOSSSlimCLIPLoader, node.MOSSQuantLoRADelivery,
    ]
