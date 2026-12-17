"""EfficientNetB3 model architecture for 5-class ICDR Diabetic Retinopathy grading."""

import torch.nn as nn
from torchvision.models import EfficientNet_B3_Weights, efficientnet_b3

DR_CLASSES: tuple[str, ...] = ("None", "Mild", "Moderate", "Severe", "Proliferative")
NUM_DR_CLASSES = len(DR_CLASSES)


def build_efficientnet_b3(
    num_classes: int = NUM_DR_CLASSES,
    pretrained_backbone: bool = False,
    dropout: float = 0.3,
) -> nn.Module:
    """Construct EfficientNetB3 with a 5-class DR classification head.

    Note: pretrained_backbone=True loads ImageNet1K backbone weights for offline
    transfer learning ONLY and must never be used as a DR classifier without
    subsequent DR training and validation.
    """
    weights = EfficientNet_B3_Weights.IMAGENET1K_V1 if pretrained_backbone else None
    model = efficientnet_b3(weights=weights)

    in_features = model.classifier[1].in_features
    model.classifier[0] = nn.Dropout(p=dropout, inplace=True)
    model.classifier[1] = nn.Linear(in_features, num_classes)
    return model


def get_target_conv_layer(model: nn.Module) -> nn.Module:
    """Return the final convolutional block of EfficientNetB3 for Grad-CAM."""
    return model.features[-1]
