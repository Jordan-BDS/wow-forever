from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.characters.models import Character
from apps.characters.serializers import OwnerSerializer
from apps.gamedata.index_views import RecipeSerializer
from apps.gamedata.models import Recipe

from .materials import ingredients, requirements
from .models import CraftRequest, CraftStatus, Materials


class ComponentSerializer(serializers.Serializer):
    item_id = serializers.IntegerField()
    name = serializers.CharField()
    count = serializers.IntegerField()
    supplied = serializers.IntegerField(allow_null=True)
    remaining = serializers.IntegerField(allow_null=True)


class CrafterCharacterSerializer(serializers.ModelSerializer):
    player_class = serializers.SlugRelatedField(slug_field="slug", read_only=True)
    owner = OwnerSerializer(read_only=True)

    class Meta:
        model = Character
        fields = ["id", "name", "player_class", "level", "owner"]
        read_only_fields = fields


class CraftRequestSerializer(serializers.ModelSerializer):
    recipient = CrafterCharacterSerializer(read_only=True, allow_null=True)
    recipient_id = serializers.PrimaryKeyRelatedField(
        source="recipient", queryset=Character.objects.all(), write_only=True, required=False, allow_null=True
    )
    supplied = serializers.DictField(
        child=serializers.IntegerField(min_value=0), required=False, write_only=True
    )
    components = serializers.SerializerMethodField()

    @extend_schema_field(ComponentSerializer(many=True))
    def get_components(self, obj) -> list[dict]:
        return list(requirements(obj))

    requester = OwnerSerializer(read_only=True)
    recipe = RecipeSerializer(read_only=True)
    recipe_id = serializers.PrimaryKeyRelatedField(
        source="recipe", queryset=Recipe.objects.all(), write_only=True
    )
    target_character = CrafterCharacterSerializer(read_only=True, allow_null=True)
    target_character_id = serializers.PrimaryKeyRelatedField(
        source="target_character",
        queryset=Character.objects.filter(owner__is_active=True),
        write_only=True,
        required=False,
        allow_null=True,
    )
    crafter = CrafterCharacterSerializer(read_only=True, allow_null=True)
    status = serializers.ChoiceField(choices=CraftStatus.choices, read_only=True)
    materials = serializers.ChoiceField(choices=Materials.choices, default=Materials.NONE)

    class Meta:
        model = CraftRequest
        fields = [
            "id",
            "requester",
            "recipient",
            "recipient_id",
            "supplied",
            "components",
            "recipe",
            "recipe_id",
            "quantity",
            "target_character",
            "target_character_id",
            "materials",
            "note",
            "status",
            "crafter",
            "created_at",
            "updated_at",
            "taken_at",
            "delivered_at",
        ]
        read_only_fields = ["created_at", "updated_at", "taken_at", "delivered_at"]
        extra_kwargs = {"quantity": {"min_value": 1, "max_value": 200}}

    def validate(self, attrs):
        recipient = attrs.get("recipient")
        if recipient and recipient.owner_id != self.context["request"].user.pk:
            raise serializers.ValidationError({"recipient_id": "Choisis un de tes personnages."})
        target: Character | None = attrs.get("target_character")
        recipe: Recipe = attrs.get("recipe") or (self.instance.recipe if self.instance else None)
        if target and recipe and not target.known_recipes.filter(recipe=recipe).exists():
            raise serializers.ValidationError(
                {"target_character_id": f"{target.name} ne connaît pas cette recette."}
            )
        if "supplied" in attrs:
            amounts = attrs["supplied"]
            required = {str(r["item_id"]): r["count"] for r in ingredients(recipe, attrs.get("quantity", 1))}
            if not required or any(k not in required or v > required[k] for k, v in amounts.items()):
                raise serializers.ValidationError(
                    {"supplied": "Composant inconnu ou quantité supérieure au besoin."}
                )
            attrs["supplied"] = {k: amounts.get(k, 0) for k in required}
            attrs["materials"] = (
                Materials.ALL
                if attrs["supplied"] == required
                else Materials.PARTIAL
                if any(amounts.values())
                else Materials.NONE
            )
        return attrs


class TakeSerializer(serializers.Serializer):
    character = serializers.PrimaryKeyRelatedField(queryset=Character.objects.all())
