package org.openehr.bench;

import com.fasterxml.jackson.annotation.JsonProperty;

import java.time.OffsetDateTime;
import java.util.List;

public final class BenchDtos {
    private BenchDtos() {}

    public record EhrReq(
            @JsonProperty("subject_id") String subjectId,
            @JsonProperty("subject_namespace") String subjectNamespace
    ) {}

    public record BodyWeightReq(
            @JsonProperty("time") String time,
            @JsonProperty("event_type") String eventType,
            @JsonProperty("weight_magnitude") double weightMagnitude,
            @JsonProperty("weight_units") String weightUnits,
            @JsonProperty("comment") String comment,
            @JsonProperty("state_of_dress") String stateOfDress,
            @JsonProperty("confounding_factors") List<String> confoundingFactors
    ) {}

    public record HeightLengthReq(
            @JsonProperty("time") String time,
            @JsonProperty("event_type") String eventType,
            @JsonProperty("height_length_magnitude") double heightLengthMagnitude,
            @JsonProperty("height_length_units") String heightLengthUnits,
            @JsonProperty("comment") String comment,
            @JsonProperty("position") String position,
            @JsonProperty("confounding_factors") String confoundingFactors
    ) {}

    public record BmiReq(
            @JsonProperty("time") String time,
            @JsonProperty("body_mass_index_magnitude") double bodyMassIndexMagnitude,
            @JsonProperty("body_mass_index_units") String bodyMassIndexUnits,
            @JsonProperty("clinical_interpretation") String clinicalInterpretation,
            @JsonProperty("comment") String comment,
            @JsonProperty("confounding_factors") String confoundingFactors,
            @JsonProperty("method") String method,
            @JsonProperty("formula") String formula
    ) {}

    public record HeadCircReq(
            @JsonProperty("time") String time,
            @JsonProperty("event_type") String eventType,
            @JsonProperty("head_circumference_magnitude") Double headCircumferenceMagnitude,
            @JsonProperty("head_circumference_units") String headCircumferenceUnits,
            @JsonProperty("comment") String comment
    ) {}

    public record CompReq(
            @JsonProperty("id") String id,
            @JsonProperty("start_time") String startTime,
            @JsonProperty("end_time") String endTime,
            @JsonProperty("composer_name") String composerName,
            @JsonProperty("body_weight") BodyWeightReq bodyWeight,
            @JsonProperty("height_length") HeightLengthReq heightLength,
            @JsonProperty("body_mass_index") BmiReq bodyMassIndex,
            @JsonProperty("head_circumference") HeadCircReq headCircumference
    ) {}

    public record ChartRow(
            @JsonProperty("composition_id") String compositionId,
            @JsonProperty("start_time") OffsetDateTime startTime,
            @JsonProperty("weight_magnitude") Double weightMagnitude,
            @JsonProperty("weight_units") String weightUnits,
            @JsonProperty("height_length_magnitude") Double heightLengthMagnitude,
            @JsonProperty("height_length_units") String heightLengthUnits,
            @JsonProperty("body_mass_index_magnitude") Double bodyMassIndexMagnitude,
            @JsonProperty("body_mass_index_units") String bodyMassIndexUnits
    ) {}
}
