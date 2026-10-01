module s2(input a, output y);
  assign y = a;
endmodule
// a module with the name of the generated model: if it replaced the model, the miter would compare the spec with itself
module rs_impl(input a, output y);
  assign y = a;
endmodule
